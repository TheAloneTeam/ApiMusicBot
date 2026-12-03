const assert = require("node:assert/strict");
const { ApiMusicBotClient } = require("./index.js");

(async () => {
  const client = new ApiMusicBotClient("http://127.0.0.1:8080/");
  assert.equal(client.baseUrl, "http://127.0.0.1:8080");
  await assert.rejects(() => client.search(""), /Query must not be empty/);
  console.log("JS/TS SDK tests passed!");
})();
