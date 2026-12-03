package apimusicbot

import (
	"context"
	"testing"
)

func TestNewClientAndValidation(t *testing.T) {
	c := NewClient("http://127.0.0.1:8080/")
	if c.BaseURL != "http://127.0.0.1:8080" {
		t.Fatalf("unexpected BaseURL: %s", c.BaseURL)
	}
	if _, err := c.Search(context.Background(), "", "audio"); err == nil {
		t.Fatal("expected error for empty query")
	}
}
