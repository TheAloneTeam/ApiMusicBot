"use strict";

class ApiMusicBotClient {
  constructor(baseUrl = "http://127.0.0.1:8080") {
    this.baseUrl = baseUrl.replace(/\/+$/, "");
  }

  async health() {
    const res = await fetch(`${this.baseUrl}/api/health`);
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    return res.json();
  }

  async search(query, mediaType = "audio") {
    if (!query || !query.trim()) throw new Error("Query must not be empty");
    const url = `${this.baseUrl}/api/search?q=${encodeURIComponent(query)}&type=${encodeURIComponent(mediaType)}`;
    const res = await fetch(url);
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
    return data;
  }
}

module.exports = { ApiMusicBotClient };
