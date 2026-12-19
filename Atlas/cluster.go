package main

import (
	"bytes"
	"crypto/sha256"
	"encoding/hex"
	"fmt"
	"io"
	"net/http"
	"os"
	"path/filepath"
	"regexp"
	"sync"
	"sync/atomic"
	"time"
)

const blockSize = 1 << 20

func digest(b []byte) string { return fmt.Sprintf("%x", sha256.Sum256(b)) }
func save(path string, b []byte) error {
	f, e := os.CreateTemp(filepath.Dir(path), ".tmp-")
	if e != nil {
		return e
	}
	defer os.Remove(f.Name())
	_, e = f.Write(b)
	if e == nil {
		e = f.Sync()
	}
	ce := f.Close()
	if e != nil {
		return e
	}
	if ce != nil {
		return ce
	}
	return os.Rename(f.Name(), path)
}

var hashPattern = regexp.MustCompile("^[0-9a-f]{64}$")

func disk(dir, key string) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.Header.Get("Authorization") != "Bearer "+key {
			w.WriteHeader(403)
			return
		}
		h := r.URL.Path[1:]
		if h == "health" {
			w.WriteHeader(200)
			return
		}
		if !hashPattern.MatchString(h) {
			w.WriteHeader(400)
			return
		}
		p := filepath.Join(dir, h)
		switch r.Method {
		case "GET":
			b, e := os.ReadFile(p)
			if e != nil {
				w.WriteHeader(404)
				return
			}
			w.Write(b)
		case "PUT":
			b, e := io.ReadAll(io.LimitReader(r.Body, blockSize+1))
			if e != nil || len(b) > blockSize || digest(b) != h {
				w.WriteHeader(400)
				return
			}
			if save(p, b) != nil {
				w.WriteHeader(500)
				return
			}
			w.WriteHeader(204)
		default:
			w.WriteHeader(405)
		}
	})
}

type cluster struct {
	urls                  []string
	key                   string
	paused                [3]atomic.Bool
	client                http.Client
	repaired, failed, rot atomic.Uint64
	scan                  sync.Mutex
}

func newCluster(urls []string, key string) *cluster {
	return &cluster{urls: urls, key: key, client: http.Client{Timeout: 2 * time.Second}}
}
func (c *cluster) call(i int, h string, data []byte) ([]byte, bool) {
	if c.paused[i].Load() {
		return nil, false
	}
	method := "GET"
	if data != nil {
		method = "PUT"
	}
	r, e := http.NewRequest(method, c.urls[i]+"/"+h, bytes.NewReader(data))
	if e != nil {
		return nil, false
	}
	r.Header.Set("Authorization", "Bearer "+c.key)
	resp, e := c.client.Do(r)
	if e != nil {
		return nil, false
	}
	defer resp.Body.Close()
	if resp.StatusCode/100 != 2 {
		return nil, false
	}
	b, e := io.ReadAll(io.LimitReader(resp.Body, blockSize+1))
	return b, e == nil && (data != nil || h == "health" || digest(b) == h)
}
func first(h string) int { b, _ := hex.DecodeString(h[:2]); return int(b[0]) % 3 }
func (c *cluster) read(h string) ([]byte, bool) {
	start := first(h) + int(c.rot.Add(1)%2)
	for j := 0; j < 3; j++ {
		if b, ok := c.call((start+j)%3, h, nil); ok {
			return b, true
		}
	}
	c.failed.Add(1)
	return nil, false
}

// Keep good copies wherever they already exist. Only fill missing slots.
func (c *cluster) ensure(h string, data []byte) (int, int) {
	var missing []int
	copies := 0
	for j := 0; j < 3; j++ {
		i := (first(h) + j) % 3
		b, ok := c.call(i, h, nil)
		if !ok {
			missing = append(missing, i)
			continue
		}
		copies++
		if data == nil {
			data = b
		}
		if copies == 2 {
			return 2, 0
		}
	}
	added := 0
	if data != nil {
		for _, i := range missing {
			if _, ok := c.call(i, h, data); ok {
				added++
				copies++
				if copies == 2 {
					break
				}
			}
		}
	}
	if copies < 2 {
		c.failed.Add(1)
	}
	return copies, added
}
