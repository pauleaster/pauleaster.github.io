import assert from "node:assert/strict";
import { test } from "node:test";

import worker from "./worker.js";

const PUBLIC_ORIGIN = "https://website.paul-john-easter.workers.dev";
const UPSTREAM_ORIGIN = "https://website-1065889383082.australia-southeast2.run.app";

function mockUpstream(testContext, responseOrHandler) {
    return testContext.mock.method(globalThis, "fetch", async (input, init) => {
        if (typeof responseOrHandler === "function") {
            return responseOrHandler(input, init);
        }
        return responseOrHandler;
    });
}

test("preserves path and query while forcing the fixed HTTPS origin", async (t) => {
    const fetchMock = mockUpstream(t, new Response("ok"));
    const request = new Request(
        "https://attacker.example:9443/a//b?next=https%3A%2F%2Fevil.example",
        { headers: { Host: "evil.example:9443" } },
    );

    await worker.fetch(request);

    const [input, init] = fetchMock.mock.calls[0].arguments;
    const upstreamUrl = new URL(input);
    assert.equal(upstreamUrl.origin, UPSTREAM_ORIGIN);
    assert.equal(upstreamUrl.pathname, "/a//b");
    assert.equal(upstreamUrl.search, "?next=https%3A%2F%2Fevil.example");
    assert.equal(init.headers.get("host"), null);
    assert.equal(init.cache, "no-store");
    assert.equal(init.redirect, "manual");
});

test("a double-slash path cannot replace the upstream hostname", async (t) => {
    const fetchMock = mockUpstream(t, new Response("ok"));
    await worker.fetch(new Request(`${PUBLIC_ORIGIN}//attacker.example/path?x=1`));

    const upstreamUrl = new URL(fetchMock.mock.calls[0].arguments[0]);
    assert.equal(upstreamUrl.origin, UPSTREAM_ORIGIN);
    assert.equal(upstreamUrl.pathname, "//attacker.example/path");
    assert.equal(upstreamUrl.search, "?x=1");
});

test("preserves GET and HEAD methods", async (t) => {
    const methods = [];
    mockUpstream(t, (_input, init) => {
        methods.push(init.method);
        return new Response(null, { status: 200 });
    });

    await worker.fetch(new Request(`${PUBLIC_ORIGIN}/get`));
    await worker.fetch(new Request(`${PUBLIC_ORIGIN}/head`, { method: "HEAD" }));

    assert.deepEqual(methods, ["GET", "HEAD"]);
});

test("preserves synthetic POST request bodies", async (t) => {
    let receivedBody = "";
    mockUpstream(t, async (_input, init) => {
        receivedBody = await new Response(init.body).text();
        return new Response("accepted", { status: 201 });
    });

    const request = new Request(`${PUBLIC_ORIGIN}/submit`, {
        method: "POST",
        headers: { "Content-Type": "application/x-www-form-urlencoded" },
        body: "field=synthetic-value",
    });
    const response = await worker.fetch(request);

    assert.equal(receivedBody, "field=synthetic-value");
    assert.equal(response.status, 201);
});

test("preserves cookies, content negotiation, conditionals, Origin, and Referer", async (t) => {
    let receivedHeaders;
    mockUpstream(t, (_input, init) => {
        receivedHeaders = init.headers;
        return new Response("ok");
    });

    await worker.fetch(new Request(`${PUBLIC_ORIGIN}/`, {
        headers: {
            Cookie: "session=abc",
            Accept: "text/html",
            "Accept-Language": "en-AU",
            "Accept-Encoding": "gzip, br",
            "If-None-Match": '"version-1"',
            "If-Modified-Since": "Wed, 21 Oct 2015 07:28:00 GMT",
            Origin: PUBLIC_ORIGIN,
            Referer: `${PUBLIC_ORIGIN}/form`,
        },
    }));

    assert.equal(receivedHeaders.get("cookie"), "session=abc");
    assert.equal(receivedHeaders.get("accept"), "text/html");
    assert.equal(receivedHeaders.get("accept-language"), "en-AU");
    assert.equal(receivedHeaders.get("accept-encoding"), "gzip, br");
    assert.equal(receivedHeaders.get("if-none-match"), '"version-1"');
    assert.equal(receivedHeaders.get("if-modified-since"), "Wed, 21 Oct 2015 07:28:00 GMT");
    assert.equal(receivedHeaders.get("origin"), PUBLIC_ORIGIN);
    assert.equal(receivedHeaders.get("referer"), `${PUBLIC_ORIGIN}/form`);
});

test("removes untrusted forwarding and hop-by-hop request headers", async (t) => {
    let receivedHeaders;
    const fetchMock = mockUpstream(t, (_input, init) => {
        receivedHeaders = init.headers;
        return new Response("ok");
    });
    const request = new Request(`${PUBLIC_ORIGIN}/`, {
        headers: {
            Forwarded: "for=192.0.2.10;host=evil.example",
            "X-Forwarded-For": "192.0.2.10",
            "X-Forwarded-Host": "evil.example",
            "X-Real-IP": "192.0.2.10",
            "CF-Connecting-IP": "192.0.2.10",
            Connection: "keep-alive, x-hop",
            "X-Hop": "remove-me",
            "Proxy-Authorization": "Basic dGVzdA==",
            "X-Keep": "preserve-me",
        },
    });

    await worker.fetch(request);

    for (const name of [
        "forwarded",
        "x-forwarded-for",
        "x-forwarded-host",
        "x-real-ip",
        "cf-connecting-ip",
        "connection",
        "keep-alive",
        "x-hop",
        "proxy-authorization",
        "host",
    ]) {
        assert.equal(receivedHeaders.get(name), null, `${name} should be removed`);
    }
    assert.equal(receivedHeaders.get("x-keep"), "preserve-me");
    assert.equal(new URL(fetchMock.mock.calls[0].arguments[0]).hostname, new URL(UPSTREAM_ORIGIN).hostname);
});

test("uses manual redirects, rewrites upstream absolute locations, and preserves others", async (t) => {
    const locations = [
        ["/relative/path?x=1", "/relative/path?x=1"],
        [
            `${UPSTREAM_ORIGIN}/account?x=1`,
            `${PUBLIC_ORIGIN}/account?x=1`,
        ],
        [
            `${UPSTREAM_ORIGIN}//double-slash/path?x=1`,
            `${PUBLIC_ORIGIN}//double-slash/path?x=1`,
        ],
        [
            `//${new URL(UPSTREAM_ORIGIN).host}/relative-authority`,
            `${PUBLIC_ORIGIN}/relative-authority`,
        ],
        ["https://identity.example/login", "https://identity.example/login"],
    ];

    for (const [upstreamLocation, expectedLocation] of locations) {
        let redirectMode;
        mockUpstream(t, (_input, init) => {
            redirectMode = init.redirect;
            return new Response(null, {
                status: 302,
                headers: { Location: upstreamLocation },
            });
        });

        const response = await worker.fetch(new Request(`${PUBLIC_ORIGIN}/redirect`));
        assert.equal(redirectMode, "manual");
        assert.equal(response.status, 302);
        assert.equal(response.headers.get("location"), expectedLocation);
        t.mock.restoreAll();
    }
});

test("does not rewrite an upstream redirect to an unapproved request hostname", async (t) => {
    mockUpstream(t, new Response(null, {
        status: 302,
        headers: { Location: `${UPSTREAM_ORIGIN}/account` },
    }));

    const response = await worker.fetch(new Request("https://attacker.example/redirect"));
    assert.equal(response.headers.get("location"), `${PUBLIC_ORIGIN}/account`);
});

test("rewrites upstream redirects to the future production hostname", async (t) => {
    mockUpstream(t, new Response(null, {
        status: 302,
        headers: { Location: `${UPSTREAM_ORIGIN}/account` },
    }));

    const response = await worker.fetch(new Request("https://pauleaster.dev/redirect"));
    assert.equal(response.headers.get("location"), "https://pauleaster.dev/account");
});

test("preserves Range requests and partial-content responses", async (t) => {
    let receivedHeaders;
    mockUpstream(t, (_input, init) => {
        receivedHeaders = init.headers;
        return new Response("bytes 0-4", {
            status: 206,
            headers: {
                "Accept-Ranges": "bytes",
                "Content-Range": "bytes 0-4/10",
                ETag: '"range-version"',
            },
        });
    });

    const response = await worker.fetch(new Request(`${PUBLIC_ORIGIN}/asset.bin`, {
        headers: { Range: "bytes=0-4", "If-Range": '"range-version"' },
    }));

    assert.equal(receivedHeaders.get("range"), "bytes=0-4");
    assert.equal(receivedHeaders.get("if-range"), '"range-version"');
    assert.equal(response.status, 206);
    assert.equal(response.headers.get("accept-ranges"), "bytes");
    assert.equal(response.headers.get("content-range"), "bytes 0-4/10");
    assert.equal(await response.text(), "bytes 0-4");
});

test("preserves upstream 404 and 500 responses", async (t) => {
    for (const status of [404, 500]) {
        mockUpstream(t, new Response(`upstream-${status}`, {
            status,
            headers: { "X-Origin-Status": String(status) },
        }));
        const response = await worker.fetch(new Request(`${PUBLIC_ORIGIN}/status`));
        assert.equal(response.status, status);
        assert.equal(response.headers.get("x-origin-status"), String(status));
        assert.equal(await response.text(), `upstream-${status}`);
        t.mock.restoreAll();
    }
});

test("returns a generic no-store gateway error when fetch fails", async (t) => {
    t.mock.method(console, "error", () => {});
    mockUpstream(t, () => {
        throw new Error("private upstream detail");
    });

    const response = await worker.fetch(new Request(`${PUBLIC_ORIGIN}/`));

    assert.equal(response.status, 502);
    assert.equal(response.headers.get("cache-control"), "no-store");
    assert.equal(response.headers.get("content-type"), "text/plain; charset=utf-8");
    assert.equal(await response.text(), "Bad Gateway");
});

test("preserves multiple Set-Cookie headers", async (t) => {
    const headers = new Headers();
    headers.append("Set-Cookie", "session=abc; Path=/; HttpOnly; Secure; SameSite=Lax");
    headers.append("Set-Cookie", "csrf=xyz; Path=/; Secure; SameSite=Lax");
    mockUpstream(t, new Response("ok", { headers }));

    const response = await worker.fetch(new Request(`${PUBLIC_ORIGIN}/login`));

    const cookies = typeof response.headers.getSetCookie === "function"
        ? response.headers.getSetCookie()
        : response.headers.getAll("Set-Cookie");
    assert.deepEqual(cookies, [
        "session=abc; Path=/; HttpOnly; Secure; SameSite=Lax",
        "csrf=xyz; Path=/; Secure; SameSite=Lax",
    ]);
});

test("does not restore Set-Cookie when Connection nominates it as hop-by-hop", async (t) => {
    const headers = new Headers();
    headers.append("Connection", "Set-Cookie");
    headers.append("Set-Cookie", "session=abc; Path=/; HttpOnly");
    mockUpstream(t, new Response("ok", { headers }));

    const response = await worker.fetch(new Request(`${PUBLIC_ORIGIN}/`));

    assert.equal(response.headers.get("connection"), null);
    assert.deepEqual(response.headers.getSetCookie(), []);
});

test("preserves 304 status with a null body and conditional response headers", async (t) => {
    mockUpstream(t, new Response(null, {
        status: 304,
        headers: {
            ETag: '"cached-version"',
            "Last-Modified": "Wed, 21 Oct 2015 07:28:00 GMT",
            Vary: "Accept-Encoding",
        },
    }));

    const response = await worker.fetch(new Request(`${PUBLIC_ORIGIN}/resource`, {
        headers: { "If-None-Match": '"cached-version"' },
    }));

    assert.equal(response.status, 304);
    assert.equal(response.body, null);
    assert.equal(response.headers.get("etag"), '"cached-version"');
    assert.equal(response.headers.get("last-modified"), "Wed, 21 Oct 2015 07:28:00 GMT");
    assert.equal(response.headers.get("vary"), "Accept-Encoding");
});

test("preserves 204 status with a null body", async (t) => {
    mockUpstream(t, new Response(null, {
        status: 204,
        headers: { "X-Operation-Status": "completed" },
    }));

    const response = await worker.fetch(new Request(`${PUBLIC_ORIGIN}/operation`, {
        method: "POST",
        body: "synthetic",
    }));

    assert.equal(response.status, 204);
    assert.equal(response.body, null);
    assert.equal(response.headers.get("x-operation-status"), "completed");
});

test("strips hop-by-hop response headers and preserves streaming bodies", async (t) => {
    let pulls = 0;
    const body = new ReadableStream({
        pull(controller) {
            pulls += 1;
            if (pulls === 1) {
                controller.enqueue(new TextEncoder().encode("chunk"));
            } else {
                controller.close();
            }
        },
    });
    const upstream = new Response(body, {
        headers: {
            Connection: "x-hop",
            "X-Hop": "remove-me",
            "X-Upstream": "keep-me",
        },
    });
    mockUpstream(t, upstream);

    const response = await worker.fetch(new Request(`${PUBLIC_ORIGIN}/stream`));

    assert.equal(response.body, upstream.body);
    assert.equal(response.headers.get("connection"), null);
    assert.equal(response.headers.get("x-hop"), null);
    assert.equal(response.headers.get("x-upstream"), "keep-me");
    assert.equal(await response.text(), "chunk");
});
