package main

import (
	"crypto/rand"
	_ "embed"
	"encoding/hex"
	"fmt"
	"log"
	"net/http"
	"os"
	"os/exec"
	"os/signal"
	"strings"
	"syscall"
	"time"
)

//go:embed index.html
var page []byte

//go:embed app.js
var script []byte

//go:embed style.css
var style []byte

func token() string { var b [24]byte; rand.Read(b[:]); return hex.EncodeToString(b[:]) }
func env(k, d string) string {
	if v := os.Getenv(k); v != "" {
		return v
	}
	return d
}
func main() {
	dir := env("DATA", "data")
	if e := os.MkdirAll(dir, 0700); e != nil {
		log.Fatal(e)
	}
	addr := env("ADDR", "127.0.0.1:8080")
	key := os.Getenv("NODE_KEY")
	var handler http.Handler
	if os.Getenv("ROLE") == "node" {
		if key == "" {
			log.Fatal("NODE_KEY required")
		}
		handler = disk(dir, key)
	} else {
		urls := strings.Split(os.Getenv("NODES"), ",")
		if urls[0] == "" {
			urls = nil
			key = token()
			for i := 1; i <= 3; i++ {
				a := fmt.Sprintf("127.0.0.1:%d", 19080+i)
				urls = append(urls, "http://"+a)
				cmd := exec.Command(os.Args[0])
				cmd.Env = append(os.Environ(), "ROLE=node", "ADDR="+a, "NODE_KEY="+key, fmt.Sprintf("DATA=%s/node%d", dir, i))
				cmd.Stderr = os.Stderr
				if e := cmd.Start(); e != nil {
					panic(e)
				}
				defer func() { cmd.Process.Kill(); cmd.Wait() }()
			}
		}
		if len(urls) != 3 || key == "" {
			panic("configure three nodes and NODE_KEY")
		}
		s := openStore(dir, newCluster(urls, key))
		handler = s.routes()
		go func() {
			for {
				time.Sleep(30 * time.Second)
				s.scrub()
			}
		}()
		log.Println("Atlas http://" + addr)
	}
	srv := http.Server{Addr: addr, Handler: handler, ReadHeaderTimeout: 5 * time.Second, ReadTimeout: 60 * time.Second, IdleTimeout: 60 * time.Second}
	sig := make(chan os.Signal, 1)
	signal.Notify(sig, os.Interrupt, syscall.SIGTERM)
	go func() { <-sig; srv.Close() }()
	if e := srv.ListenAndServe(); e != http.ErrServerClosed {
		log.Print(e)
	}
}
