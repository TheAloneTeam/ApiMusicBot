# Compatibility Matrix

| Language | Location | Status | Verified In |
| :--- | :--- | :--- | :--- |
| Python 3.10+ | `src/apimusicbot/` | Verified | `pytest -m "not integration"` (27 passed) |
| C (C11) | `sdk/c/` | Verified | `gcc -Wall -Wextra -std=c11` |
| C++ (C++17) | `sdk/cpp/` | Verified | `g++ -Wall -Wextra -std=c++17` |
| JavaScript / TS | `sdk/js/` | Verified | `node sdk/js/test.js` |
| Go 1.21+ | `sdk/go/` | Source provided | Requires Go toolchain (`go test ./...`) |
