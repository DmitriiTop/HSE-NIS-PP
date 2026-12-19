package main

import (
	"crypto/pbkdf2"
	"crypto/sha256"
	"encoding/json"
	"fmt"
	"os"
	"sync"
	"time"
)

type account struct{ Salt, Hash string }

func password(p, s string) string {
	b, e := pbkdf2.Key(sha256.New, p, []byte(s), 600000, 32)
	if e != nil {
		panic(e)
	}
	return fmt.Sprintf("%x", b)
}

type version struct {
	Blocks     []string
	Size, Time int64
}
type file struct {
	ID, Owner, Name, Folder, Reader, Link string
	Trash                                 bool
	Versions                              []version
}
type upload struct {
	ID, Owner, Name, Folder, Target string
	Size                            int64
	Blocks                          []string
}
type catalog struct {
	Admin   string
	Users   map[string]account
	Files   map[string]*file
	Jobs    map[string]*upload
	Folders map[string][]string
}
type session struct {
	user  string
	until time.Time
}
type store struct {
	sync.Mutex
	catalog
	path     string
	sessions map[string]session
	c        *cluster
	last     string
}

func openStore(dir string, c *cluster) *store {
	s := &store{path: dir + "/catalog.json", sessions: map[string]session{}, c: c}
	s.Users = map[string]account{}
	s.Files = map[string]*file{}
	s.Jobs = map[string]*upload{}
	s.Folders = map[string][]string{}
	b, e := os.ReadFile(s.path)
	if e == nil {
		if err := json.Unmarshal(b, &s.catalog); err != nil {
			panic(err)
		}
	} else if !os.IsNotExist(e) {
		panic(e)
	}
	return s
}

// Call with the catalog locked. Roll back in memory if persistence fails.
func (s *store) commit(change func()) error {
	old, _ := json.Marshal(s.catalog)
	change()
	b, _ := json.Marshal(s.catalog)
	if err := save(s.path, b); err != nil {
		s.catalog = catalog{}
		json.Unmarshal(old, &s.catalog)
		return err
	}
	return nil
}
func (s *store) inventory() (map[string]bool, int64) {
	hashes := map[string]bool{}
	var total int64
	for _, f := range s.Files {
		for _, v := range f.Versions {
			total += v.Size
			for _, h := range v.Blocks {
				hashes[h] = true
			}
		}
	}
	return hashes, total
}
func (s *store) scrub() {
	if !s.c.scan.TryLock() {
		return
	}
	defer s.c.scan.Unlock()
	s.Lock()
	blocks, _ := s.inventory()
	s.Unlock()
	weak, lost := 0, 0
	for h := range blocks {
		n, k := s.c.ensure(h, nil)
		s.c.repaired.Add(uint64(k))
		if n == 0 {
			lost++
		} else if n < 2 {
			weak++
		}
	}
	s.Lock()
	defer s.Unlock()
	s.last = fmt.Sprintf("%s UTC · проверено %d · одна копия %d · недоступно %d", time.Now().UTC().Format("15:04:05"), len(blocks), weak, lost)
}
