package main

import (
	"crypto/tls"
	"fmt"
	"example.com/shop/internal/store"
)

func main() {
	cfg := &tls.Config{InsecureSkipVerify: true}
	q := fmt.Sprintf("SELECT name FROM users WHERE id = %s", store.ID())
	fmt.Println(cfg, q)
}
