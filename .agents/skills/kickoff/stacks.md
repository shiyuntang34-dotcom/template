# 各技术栈怎么接上门禁

只读你选的那一节。除“其他”外，每一节都在 2026-12-30 用真实项目走过一遍：装依赖、检查、一次修复的红证明、断网测试。版本会变，跑不通以工具自己的文档为准。

三条通用的：

- 断网要在测试入口统一做，只放行本机，并且**清掉代理变量**。开发机和云端会话常有本机代理，只拦外网地址的话，请求会从 `127.0.0.1` 的代理漏出去。
- 一次修复的测试用 `import * as x` 或 `import x`，不要直接导入修复里新加的名字。否则撤掉修复后是装载错误，不算红。
- 格式化和静态检查把 `kit/` 排除掉，那是门禁自己的代码。

## Python（uv + pytest）

```
"install": "uv sync --frozen",
"commands": [{"name": "test", "run": "uv run --frozen pytest -q"}]
```

`tests/conftest.py`：

```python
import os
import socket

for name in [k for k in os.environ if k.lower().endswith("_proxy")]:
    del os.environ[name]

LOCAL = {"localhost", "127.0.0.1", "::1", None}
_connect, _lookup = socket.socket.connect, socket.getaddrinfo


def connect(self, address):
    if isinstance(address, tuple) and address[0] not in LOCAL:
        raise RuntimeError(f"测试不许联网：{address}")
    return _connect(self, address)


def lookup(host, *args, **kwargs):
    if host not in LOCAL:
        raise RuntimeError(f"测试不许联网：{host}")
    return _lookup(host, *args, **kwargs)


socket.socket.connect, socket.getaddrinfo = connect, lookup
```

`tests/test_offline.py`：

```python
import urllib.request

import pytest


def test_network_is_blocked():
    with pytest.raises(RuntimeError, match="不许联网"):
        urllib.request.urlopen("https://example.com")
```

CI 的 runner 上没有 uv 就在 `gate.yml` 的“装依赖”之前加一步 `pipx install uv`。

## Node / TypeScript

```
"install": "npm ci",
"commands": [{"name": "test", "run": "npm test --silent"}]
```

用 TypeScript 就再加一条 `{"name": "types", "run": "npx tsc --noEmit"}`，测试工具一般不查类型。

`test/offline.js`，对 `fetch`、`http`、`https` 都有效：

```js
import net from "node:net"

const local = new Set(["localhost", "127.0.0.1", "::1", undefined])
const connect = net.Socket.prototype.connect
net.Socket.prototype.connect = function (...args) {
  const first = Array.isArray(args[0]) ? args[0][0] : args[0]
  const host = typeof first === "object" ? first.host : typeof args[1] === "string" ? args[1] : undefined
  if (!local.has(host)) throw new Error(`测试不许联网：${host}`)
  return connect.apply(this, args)
}
for (const k of Object.keys(process.env)) if (/_proxy$/i.test(k)) delete process.env[k]
```

- 自带的测试工具：`"test": "node --import ./test/offline.js --test"`。
- Vitest：`vitest.config` 里写 `test: { setupFiles: ["./test/offline.js"] }`，命令用 `vitest run`，不要用会一直监视的 `vitest`。

`test/offline.test.js`（Vitest 把前两行换成 `import { test, expect } from "vitest"`，断言用 `await expect(fetch(...)).rejects.toMatchObject({ cause: { message: expect.stringMatching(/不许联网/) } })`）：

```js
import test from "node:test"
import assert from "node:assert"

test("测试连不上外网", async () => {
  await assert.rejects(fetch("https://example.com"), e => /不许联网/.test(e.cause?.message))
})
```

界面项目：把一条端到端测试（如 Playwright）放进 `commands`，它才是用户路径。`webServer` 用构建后的产物，不用开发服务器。

## Go

```
"install": "go mod download",
"commands": [{"name": "vet", "run": "go vet ./..."}, {"name": "test", "run": "go test ./..."},
             {"name": "offline", "run": "go test -count=1 ./internal/offline"}]
```

Go 没有全局的测试入口，每个包要自己接入，所以再加一条“谁没接入”的检查。`internal/offline/offline.go`：

```go
// Package offline 让测试连不上外网。每个有测试的包写一行：func TestMain(m *testing.M) { offline.Run(m) }
package offline

import (
	"context"
	"fmt"
	"net"
	"net/http"
	"os"
	"testing"
)

func Run(m *testing.M) {
	t := http.DefaultTransport.(*http.Transport).Clone()
	t.Proxy = nil
	t.DialContext = func(ctx context.Context, network, addr string) (net.Conn, error) {
		host, _, _ := net.SplitHostPort(addr)
		if ip := net.ParseIP(host); host != "localhost" && (ip == nil || !ip.IsLoopback()) {
			return nil, fmt.Errorf("测试不许联网：%s", addr)
		}
		return (&net.Dialer{}).DialContext(ctx, network, addr)
	}
	http.DefaultTransport = t
	os.Exit(m.Run())
}
```

`internal/offline/offline_test.go`，把 `example.com/svc` 换成你的模块名：

```go
package offline

import (
	"net/http"
	"os/exec"
	"strings"
	"testing"
)

func TestMain(m *testing.M) { Run(m) }

func TestNetworkIsBlocked(t *testing.T) {
	_, err := http.Get("https://example.com")
	if err == nil || !strings.Contains(err.Error(), "不许联网") {
		t.Fatalf("应该连不上，得到 %v", err)
	}
}

func TestEveryPackageIsOffline(t *testing.T) {
	out, err := exec.Command("go", "list", "-f",
		`{{if or .TestGoFiles .XTestGoFiles}}{{.ImportPath}} {{join .TestImports ","}},{{join .XTestImports ","}}{{end}}`, "example.com/svc/...").Output()
	if err != nil {
		t.Fatal(err)
	}
	for _, line := range strings.Split(strings.TrimSpace(string(out)), "\n") {
		pkg, imports, _ := strings.Cut(line, " ")
		if !strings.HasSuffix(pkg, "internal/offline") && !strings.Contains(imports, "internal/offline") {
			t.Errorf("%s 的测试没有接入 offline.Run", pkg)
		}
	}
}
```

`offline` 单独跑一次并加 `-count=1`，是因为 `go test` 会缓存结果：新加了没接入的包，缓存里的旧结果仍然是绿的。它只管默认的 HTTP 客户端，自己拨号的代码拦不住。

## 其他

没有走过的，按下面五条自己接，接完在这里补一节：

1. `install` 用锁文件；`commands` 能在一个干净的克隆里直接跑。
2. 测试文件的路径能被 `kit.json` 的 `test_globs` 认出来。
3. 依赖目录写进 `redproof.dep_dirs`。
4. 编译错误的特征写进 `redproof.invalid_red`。先故意写一个编译不过的版本，看 `./dev redproof` 会不会误当成红。
5. 测试和实现写在同一个文件里（比如 Rust 的 `#[cfg(test)]`），撤修复会把测试一起撤掉。放到 `tests/`，或用 `--break` 给破坏补丁。
