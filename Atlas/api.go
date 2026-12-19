package main

import (
	"crypto/subtle"
	"encoding/json"
	"fmt"
	"io"
	"mime"
	"net/http"
	"regexp"
	"slices"
	"strconv"
	"strings"
	"time"
)

type input struct {
	User, Password, Name, Folder, ID, Reader string
	Size                                     int64
	Index                                    int
}

var login = regexp.MustCompile("^[a-zA-Z0-9_-]{3,32}$")

func valid(v string) bool {
	return len(v) > 0 && len(v) <= 180 && !strings.ContainsAny(v, "/\\\r\n\x00")
}
func reply(w http.ResponseWriter, v any) {
	w.Header().Set("Content-Type", "application/json")
	json.NewEncoder(w).Encode(v)
}
func bad(w http.ResponseWriter, msg string) { http.Error(w, msg, 400) }
func (s *store) routes() http.Handler {
	m := http.NewServeMux()
	m.HandleFunc("GET /app.js", func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "text/javascript; charset=utf-8")
		w.Write(script)
	})
	m.HandleFunc("GET /style.css", func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "text/css")
		w.Write(style)
	})
	m.HandleFunc("GET /{$}", func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "text/html; charset=utf-8")
		w.Write(page)
	})
	m.HandleFunc("POST /api/{action}", s.api)
	m.HandleFunc("GET /download/{id}", s.download)
	safe := http.NewCrossOriginProtection().Handler(m)
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Cache-Control", "no-store")
		w.Header().Set("X-Content-Type-Options", "nosniff")
		w.Header().Set("Referrer-Policy", "no-referrer")
		w.Header().Set("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'; frame-ancestors 'none'")
		safe.ServeHTTP(w, r)
	})
}
func (s *store) user(r *http.Request) string {
	c, e := r.Cookie("atlas")
	if e != nil {
		return ""
	}
	a := s.sessions[c.Value]
	if time.Now().Before(a.until) {
		return a.user
	}
	delete(s.sessions, c.Value)
	return ""
}
func (s *store) auth(w http.ResponseWriter, q input, register bool) {
	if !login.MatchString(q.User) || len(q.Password) < 8 || len(q.Password) > 256 {
		bad(w, "Логин 3–32 знака (A–Z, цифры, _ или -), пароль от 8 символов")
		return
	}
	s.Lock()
	a, exists := s.Users[q.User]
	s.Unlock()
	if register {
		a.Salt = token()
	}
	hash := password(q.Password, a.Salt)
	s.Lock()
	defer s.Unlock()
	if register {
		if _, ok := s.Users[q.User]; ok {
			bad(w, "Логин занят")
			return
		}
		if s.commit(func() {
			if s.Admin == "" {
				s.Admin = q.User
			}
			s.Users[q.User] = account{a.Salt, hash}
		}) != nil {
			bad(w, "Ошибка записи")
			return
		}
	} else if !exists || subtle.ConstantTimeCompare([]byte(hash), []byte(a.Hash)) != 1 {
		bad(w, "Проверьте логин и пароль")
		return
	}
	id := token()
	s.sessions[id] = session{q.User, time.Now().Add(12 * time.Hour)}
	http.SetCookie(w, &http.Cookie{Name: "atlas", Value: id, Path: "/", HttpOnly: true, SameSite: http.SameSiteStrictMode})
	reply(w, true)
}
func (s *store) api(w http.ResponseWriter, r *http.Request) {
	op := r.PathValue("action")
	var q input
	if op != "block" && json.NewDecoder(http.MaxBytesReader(w, r.Body, 8192)).Decode(&q) != nil {
		bad(w, "Ожидался JSON")
		return
	}
	if op == "register" || op == "login" {
		s.auth(w, q, op == "register")
		return
	}
	s.Lock()
	u := s.user(r)
	if u == "" {
		s.Unlock()
		http.Error(w, "Войдите в аккаунт", 401)
		return
	}
	admin := u == s.Admin
	if op == "inspect" {
		f := s.Files[q.ID]
		if f == nil || f.Owner != u {
			s.Unlock()
			http.Error(w, "Нет доступа", 403)
			return
		}
		hashes := f.Versions[len(f.Versions)-1].Blocks
		s.Unlock()
		s.inspect(w, hashes)
		return
	}
	if op == "block" {
		s.Unlock()
		s.block(w, r, u)
		return
	}
	if admin && (op == "status" || op == "pause" || op == "repair") {
		s.Unlock()
		if op == "pause" && q.Index >= 0 && q.Index < 3 {
			p := &s.c.paused[q.Index]
			p.Store(!p.Load())
		}
		if op == "repair" {
			s.scrub()
		}
		s.status(w)
		return
	}
	defer s.Unlock()
	write := func(fn func(), v any) {
		if s.commit(fn) != nil {
			bad(w, "Не удалось сохранить каталог")
			return
		}
		reply(w, v)
	}
	switch op {
	case "logout":
		c, _ := r.Cookie("atlas")
		delete(s.sessions, c.Value)
		reply(w, true)
		return
	case "list":
		files := []file{}
		jobs := []*upload{}
		for _, f := range s.Files {
			if f.Owner == u {
				files = append(files, *f)
			} else if f.Reader == u && !f.Trash {
				x := *f
				x.Link = ""
				x.Folder = ""
				x.Versions = x.Versions[len(x.Versions)-1:]
				files = append(files, x)
			}
		}
		for _, j := range s.Jobs {
			if j.Owner == u {
				jobs = append(jobs, j)
			}
		}
		reply(w, map[string]any{"User": u, "Admin": admin, "Files": files, "Jobs": jobs, "Folders": s.Folders[u]})
		return
	case "folder":
		if !valid(q.Name) || slices.Contains(s.Folders[u], q.Name) {
			bad(w, "Проверьте название папки")
			return
		}
		write(func() { s.Folders[u] = append(s.Folders[u], q.Name) }, true)
		return
	case "begin":
		if !valid(q.Name) || q.Size < 0 || q.Size > 512*blockSize || q.Folder != "" && !slices.Contains(s.Folders[u], q.Folder) {
			bad(w, "Проверьте имя, папку и размер (до 512 МиБ)")
			return
		}
		if q.ID != "" {
			f := s.Files[q.ID]
			if f == nil || f.Owner != u || f.Trash {
				bad(w, "Нет доступа")
				return
			}
		}
		j := &upload{token(), u, q.Name, q.Folder, q.ID, q.Size, []string{}}
		write(func() { s.Jobs[j.ID] = j }, j)
		return
	case "finish", "cancel":
		j := s.Jobs[q.ID]
		if j == nil || j.Owner != u {
			bad(w, "Загрузка не найдена")
			return
		}
		if op == "cancel" {
			write(func() { delete(s.Jobs, q.ID) }, true)
			return
		}
		if int64(len(j.Blocks)) != (j.Size+blockSize-1)/blockSize {
			bad(w, "Файл загружен не полностью")
			return
		}
		f := s.Files[j.Target]
		if j.Target == "" {
			f = &file{ID: token(), Name: j.Name, Folder: j.Folder, Owner: u}
		} else if f == nil || f.Trash || f.Owner != u {
			bad(w, "Файл недоступен")
			return
		}
		write(func() {
			f.Versions = append(f.Versions, version{j.Blocks, j.Size, time.Now().Unix()})
			s.Files[f.ID] = f
			delete(s.Jobs, q.ID)
		}, f.ID)
		return
	}
	f := s.Files[q.ID]
	if f == nil || f.Owner != u {
		http.Error(w, "Нет доступа", 403)
		return
	}
	switch op {
	case "trash":
		write(func() { f.Trash = !f.Trash; f.Link = ""; f.Reader = "" }, true)
	case "link":
		write(func() {
			if f.Link == "" {
				f.Link = token()
			} else {
				f.Link = ""
			}
		}, true)
	case "share":
		if _, ok := s.Users[q.Reader]; q.Reader != "" && (!ok || q.Reader == u) {
			bad(w, "Укажите другого пользователя Atlas")
			return
		}
		write(func() { f.Reader = q.Reader }, true)
	case "move":
		if q.Folder != "" && !slices.Contains(s.Folders[u], q.Folder) {
			bad(w, "Папка не найдена")
			return
		}
		write(func() { f.Folder = q.Folder }, true)
	case "rename":
		if !valid(q.Name) {
			bad(w, "Проверьте имя")
			return
		}
		write(func() { f.Name = q.Name }, true)
	case "restore":
		if q.Index < 0 || q.Index >= len(f.Versions) {
			bad(w, "Нет версии")
			return
		}
		write(func() { v := f.Versions[q.Index]; v.Time = time.Now().Unix(); f.Versions = append(f.Versions, v) }, true)
	default:
		bad(w, "Нет операции")
	}
}
func (s *store) block(w http.ResponseWriter, r *http.Request, u string) {
	id := r.URL.Query().Get("id")
	i, e := strconv.Atoi(r.URL.Query().Get("i"))
	s.Lock()
	j := s.Jobs[id]
	if e != nil || j == nil || j.Owner != u || i != len(j.Blocks) {
		s.Unlock()
		bad(w, "Проверьте позицию блока")
		return
	}
	size := min(int64(blockSize), j.Size-int64(i)*blockSize)
	s.Unlock()
	b, e := io.ReadAll(http.MaxBytesReader(w, r.Body, blockSize))
	if e != nil || size <= 0 || int64(len(b)) != size {
		bad(w, "Неверная длина")
		return
	}
	h := digest(b)
	if n, _ := s.c.ensure(h, b); n < 2 {
		http.Error(w, "Для записи нужны два узла", 503)
		return
	}
	s.Lock()
	defer s.Unlock()
	if s.Jobs[id] != j || len(j.Blocks) != i {
		bad(w, "Состояние загрузки изменилось")
		return
	}
	if s.commit(func() { j.Blocks = append(j.Blocks, h) }) != nil {
		bad(w, "Ошибка каталога")
		return
	}
	reply(w, h)
}
func (s *store) download(w http.ResponseWriter, r *http.Request) {
	s.Lock()
	u := s.user(r)
	f := s.Files[r.PathValue("id")]
	q := r.URL.Query()
	if f == nil || f.Trash || !(u == f.Owner || u != "" && u == f.Reader || f.Link != "" && q.Get("key") == f.Link) {
		s.Unlock()
		http.NotFound(w, r)
		return
	}
	i := len(f.Versions) - 1
	if q.Has("v") {
		n, e := strconv.Atoi(q.Get("v"))
		if e != nil || u != f.Owner || n < 0 || n > i {
			s.Unlock()
			http.NotFound(w, r)
			return
		}
		i = n
	}
	v, name := f.Versions[i], f.Name
	s.Unlock()
	w.Header().Set("Content-Type", "application/octet-stream")
	w.Header().Set("Content-Disposition", mime.FormatMediaType("attachment", map[string]string{"filename": name}))
	w.Header().Set("Content-Length", fmt.Sprint(v.Size))
	for k, h := range v.Blocks {
		b, ok := s.c.read(h)
		if !ok {
			if k == 0 {
				w.Header().Del("Content-Disposition")
				w.Header().Del("Content-Length")
				http.Error(w, "Нет доступной копии", 503)
				return
			}
			panic(http.ErrAbortHandler)
		}
		if _, e := w.Write(b); e != nil {
			return
		}
	}
}
func (s *store) status(w http.ResponseWriter) {
	var nodes []string
	for i := range s.c.urls {
		state := "online"
		if s.c.paused[i].Load() {
			state = "paused"
		} else if _, ok := s.c.call(i, "health", nil); !ok {
			state = "offline"
		}
		nodes = append(nodes, state)
	}
	s.Lock()
	defer s.Unlock()
	b, total := s.inventory()
	reply(w, map[string]any{"nodes": nodes, "blocks": len(b), "bytes": total, "last": s.last, "repairs": s.c.repaired.Load(), "errors": s.c.failed.Load()})
}

// Inspect the current version without changing the placement of its blocks.
func (s *store) inspect(w http.ResponseWriter, hashes []string) {
	type location struct {
		Hash   string
		Copies [3]bool
	}
	rows := []location{}
	for _, h := range hashes[:min(16, len(hashes))] {
		row := location{Hash: h}
		for i := range row.Copies {
			_, row.Copies[i] = s.c.call(i, h, nil)
		}
		rows = append(rows, row)
	}
	reply(w, rows)
}
