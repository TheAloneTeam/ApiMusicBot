package apimusicbot

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"net/http"
	"net/url"
	"strings"
)

type Track struct {
	Title     string `json:"title"`
	Artist    string `json:"artist"`
	Platform  string `json:"platform"`
	URL       string `json:"url"`
	StreamURL string `json:"stream_url"`
	MediaType string `json:"media_type"`
}

type Client struct {
	BaseURL    string
	HTTPClient *http.Client
}

func NewClient(baseURL string) *Client {
	if baseURL == "" {
		baseURL = "http://127.0.0.1:8080"
	}
	return &Client{
		BaseURL:    strings.TrimRight(baseURL, "/"),
		HTTPClient: &http.Client{},
	}
}

func (c *Client) Search(ctx context.Context, query, mediaType string) (*Track, error) {
	if strings.TrimSpace(query) == "" {
		return nil, errors.New("query must not be empty")
	}
	if mediaType == "" {
		mediaType = "audio"
	}
	endpoint := fmt.Sprintf("%s/api/search?q=%s&type=%s", c.BaseURL, url.QueryEscape(query), url.QueryEscape(mediaType))
	req, err := http.NewRequestWithContext(ctx, http.MethodGet, endpoint, nil)
	if err != nil {
		return nil, err
	}
	resp, err := c.HTTPClient.Do(req)
	if err != nil {
		return nil, err
	}
	defer resp.Body.Close()

	var track Track
	if err := json.NewDecoder(resp.Body).Decode(&track); err != nil {
		return nil, err
	}
	return &track, nil
}
