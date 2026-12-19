package main

import (
	"bytes"
	"encoding/json"
	"fmt"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"testing"
)

type localTransport map[string]http.Handler

func (l localTransport) RoundTrip(r *http.Request) (*http.Response, error) {
	w := httptest.NewRecorder()
	l[r.URL.Host].ServeHTTP(w, r)
	return w.Result(), nil
}

type fixture struct {
	t      *testing.T
	s      *store
	dirs   []string
	cookie *http.Cookie
}

func setup(t *testing.T) *fixture {
	t.Helper()
	l := localTransport{}
	c := newCluster([]string{"http://a", "http://b", "http://c"}, "secret")
	c.client.Transport = l
	x := &fixture{t: t, s: openStore(t.TempDir(), c)}
	for _, u := range c.urls {
		dir := t.TempDir()
		x.dirs = append(x.dirs, dir)
		l[u[7:]] = disk(dir, c.key)
	}
	x.call("register", input{User: "alice", Password: "password1"}, 200)
	return x
}
func (x *fixture) call(op string, q any, status int) []byte {
	x.t.Helper()
	b, ok := q.([]byte)
	if !ok {
		b, _ = json.Marshal(q)
	}
	method, path := "POST", "/api/"+op
	if op[0] == '/' {
		method, path = "GET", op
	}
	r := httptest.NewRequest(method, path, bytes.NewReader(b))
	if x.cookie != nil {
		r.AddCookie(x.cookie)
	}
	w := httptest.NewRecorder()
	x.s.routes().ServeHTTP(w, r)
	if w.Code != status {
		x.t.Fatalf("%s: got %d expected %d: %.100s", op, w.Code, status, w.Body.String())
	}
	if a := w.Result().Cookies(); len(a) > 0 {
		x.cookie = a[0]
	}
	return w.Body.Bytes()
}
func (x *fixture) begin(id string, size int) string {
	var j upload
	json.Unmarshal(x.call("begin", input{Name: "demo.bin", Size: int64(size), ID: id}, 200), &j)
	return j.ID
}
func (x *fixture) finish(j string) string {
	var id string
	json.Unmarshal(x.call("finish", input{ID: j}, 200), &id)
	return id
}
func (x *fixture) put(id string, b []byte) string {
	j := x.begin(id, len(b))
	for i := 0; i*blockSize < len(b); i++ {
		x.call(fmt.Sprintf("block?id=%s&i=%d", j, i), b[i*blockSize:min((i+1)*blockSize, len(b))], 200)
	}
	return x.finish(j)
}
func TestSingleFailureAndDedup(t *testing.T) {
	x := setup(t)
	b := append(bytes.Repeat([]byte{27}, 2*blockSize), 1, 2, 3)
	id := x.put("", b)
	blocks, total := x.s.inventory()
	if len(blocks) != 2 || total != int64(len(b)) {
		t.Fatal("unexpected manifest")
	}
	for h := range blocks {
		n := 0
		for _, dir := range x.dirs {
			if _, e := os.Stat(filepath.Join(dir, h)); e == nil {
				n++
			}
		}
		if n != 2 {
			t.Fatal("replicas", n)
		}
	}
	for i := range x.dirs {
		x.call("pause", input{Index: i}, 200)
		if !bytes.Equal(b, x.call("/download/"+id, nil, 200)) {
			t.Fatal("content mismatch", i)
		}
		x.call("pause", input{Index: i}, 200)
	}
	t.Log("2 MiB + 3 bytes, 2 unique blocks, 3/3 single-node failures survived")
}
func TestCorruptionAndRepair(t *testing.T) {
	x := setup(t)
	b := []byte("original")
	id := x.put("", b)
	h := digest(b)
	p := filepath.Join(x.dirs[first(h)], h)
	if e := os.WriteFile(p, []byte("corrupt"), 0600); e != nil {
		t.Fatal(e)
	}
	if !bytes.Equal(x.call("/download/"+id, nil, 200), b) {
		t.Fatal("bad fallback")
	}
	x.call("repair", input{}, 200)
	data, _ := os.ReadFile(p)
	if !bytes.Equal(data, b) || x.s.c.repaired.Load() != 1 {
		t.Fatal("repair failed")
	}
}
func TestResumeAfterRestartAndQuorum(t *testing.T) {
	x := setup(t)
	j := x.begin("", blockSize+1)
	b := make([]byte, blockSize)
	x.call("block?id="+j+"&i=0", b, 200)
	x.call("finish", input{ID: j}, 400)
	x.s = openStore(filepath.Dir(x.s.path), x.s.c)
	x.call("list", input{}, 401)
	x.call("login", input{User: "alice", Password: "password1"}, 200)
	x.call("block?id="+j+"&i=0", b, 400)
	for i := 0; i < 2; i++ {
		x.call("pause", input{Index: i}, 200)
	}
	op := "block?id=" + j + "&i=1"
	x.call(op, []byte{7}, 503)
	x.call("pause", input{Index: 1}, 200)
	x.call(op, []byte{7}, 200)
	if !bytes.Equal(x.call("/download/"+x.finish(j), nil, 200), append(b, 7)) {
		t.Fatal("bad resume")
	}
}
func TestAccessVersionsTrash(t *testing.T) {
	x := setup(t)
	owner := x.cookie
	id := x.put("", []byte("old"))
	url := "/download/" + id
	x.put(id, []byte("new"))
	if string(x.call(url+"?v=0", nil, 200)) != "old" {
		t.Fatal("history")
	}
	x.call("register", input{User: "bob", Password: "password2"}, 200)
	reader := x.cookie
	x.call(url, nil, 404)
	x.call("trash", input{ID: id}, 403)
	x.call("repair", input{}, 403)
	x.cookie = owner
	x.call("share", input{ID: id, Reader: "bob"}, 200)
	x.call("link", input{ID: id}, 200)
	public := url + "?key=" + x.s.Files[id].Link
	x.cookie = nil
	x.call(public, nil, 200)
	x.cookie = reader
	x.call(url+"?v=0", nil, 404)
	if string(x.call(url, nil, 200)) != "new" {
		t.Fatal("wrong version")
	}
	x.cookie = owner
	x.call("restore", input{ID: id, Index: 0}, 200)
	if string(x.call(url, nil, 200)) != "old" {
		t.Fatal("restore")
	}
	x.call("trash", input{ID: id}, 200)
	x.call(url, nil, 404)
	x.call("trash", input{ID: id}, 200)
	x.cookie = reader
	x.call(public, nil, 404)
}
func TestNoValidCopy(t *testing.T) {
	x := setup(t)
	id := x.put("", []byte("data"))
	for i := range x.dirs {
		x.s.c.paused[i].Store(true)
	}
	x.call("/download/"+id, nil, 503)
}
func TestBlockMapAndEmptyFile(t *testing.T) {
	x := setup(t)
	id := x.put("", nil)
	if len(x.call("/download/"+id, nil, 200)) != 0 {
		t.Fatal("expected empty file")
	}
	x.put(id, []byte("test"))
	var rows []struct{ Copies [3]bool }
	json.Unmarshal(x.call("inspect", input{ID: id}, 200), &rows)
	if len(rows) != 1 {
		t.Fatal("bad map")
	}
	n := 0
	for _, ok := range rows[0].Copies {
		if ok {
			n++
		}
	}
	if n != 2 {
		t.Fatal("bad placement")
	}
}

func TestConcurrentBlockCommit(t *testing.T) {
	x := setup(t)
	j := x.begin("", 1)
	codes := make(chan int, 2)
	for _, value := range []byte{10, 20} {
		go func() {
			w := httptest.NewRecorder()
			r := httptest.NewRequest("POST", "/api/block?id="+j+"&i=0", bytes.NewReader([]byte{value}))
			r.AddCookie(x.cookie)
			x.s.routes().ServeHTTP(w, r)
			codes <- w.Code
		}()
	}
	a, b := <-codes, <-codes
	if !(a == 200 && b == 400 || a == 400 && b == 200) {
		t.Fatalf("expected one winner: %d %d", a, b)
	}
	if len(x.call("/download/"+x.finish(j), nil, 200)) != 1 {
		t.Fatal("duplicate append")
	}
}
