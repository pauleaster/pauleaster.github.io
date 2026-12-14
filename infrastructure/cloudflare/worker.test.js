import assert from "node:assert/strict";
import { test } from "node:test";

const PUBLIC_ORIGIN = "https://website.paul-john-easter.workers.dev";
const UPSTREAM_ORIGIN = "https://website-1065889383082.australia-southeast2.run.app";
const TOKEN_ENDPOINT = "https://oauth2.googleapis.com/token";
const TOKEN_AUDIENCE = "https://website-gxlzo3ncua-km.a.run.app";
const SERVICE_ACCOUNT_EMAIL =
    "website-invoker@pauleaster-website.iam.gserviceaccount.com";

const TEST_KEY_PAIR = await crypto.subtle.generateKey(
    {
        name: "RSASSA-PKCS1-v1_5",
        modulusLength: 2048,
        publicExponent: new Uint8Array([1, 0, 1]),
        hash: "SHA-256",
    },
    true,
    ["sign", "verify"],
);
const TEST_PRIVATE_KEY_DER = await crypto.subtle.exportKey("pkcs8", TEST_KEY_PAIR.privateKey);
const TEST_PRIVATE_KEY_PEM = `-----BEGIN PRIVATE KEY-----\n${
    Buffer.from(TEST_PRIVATE_KEY_DER).toString("base64").match(/.{1,64}/g).join("\n")
}\n-----END PRIVATE KEY-----\n`;
const VALID_CREDENTIALS = JSON.stringify({
    type: "service_account",
    project_id: "synthetic-project",
    private_key_id: "synthetic-key-id",
    private_key: TEST_PRIVATE_KEY_PEM,
    client_email: SERVICE_ACCOUNT_EMAIL,
    client_id: "123456789",
    token_uri: TOKEN_ENDPOINT,
});

let workerModuleSequence = 0;

async function loadWorker() {
    workerModuleSequence += 1;
    return (await import(`./worker.js?test=${workerModuleSequence}`)).default;
}

function invoke(worker, request, credentials = VALID_CREDENTIALS) {
    const env = credentials === null
        ? {}
        : { GCP_INVOKER_CREDENTIALS: credentials };
    return worker.fetch(request, env);
}

function encodeBase64Url(value) {
    return Buffer.from(value).toString("base64url");
}

function makeIdToken({
    audience = TOKEN_AUDIENCE,
    expiration = Math.floor(Date.now() / 1000) + 3600,
    issuedAt = Math.floor(Date.now() / 1000),
    issuer = "https://accounts.google.com",
    subject = "synthetic-subject",
} = {}) {
    return [
        encodeBase64Url(JSON.stringify({ alg: "RS256", typ: "JWT", kid: "google-test-key" })),
        encodeBase64Url(JSON.stringify({
            iss: issuer,
            aud: audience,
            sub: subject,
            iat: issuedAt,
            exp: expiration,
        })),
        encodeBase64Url("synthetic-signature"),
    ].join(".");
}

function credentialsWith(overrides = {}) {
    return JSON.stringify({ ...JSON.parse(VALID_CREDENTIALS), ...overrides });
}

function captureDiagnostics(testContext) {
    const messages = [];
    testContext.mock.method(console, "error", (...values) => {
        messages.push(values.map((value) => (
            typeof value === "string" ? value : "[non-string diagnostic]"
        )).join(" "));
    });
    return messages;
}

function mockUpstream(testContext, responseOrHandler, options = {}) {
    return testContext.mock.method(globalThis, "fetch", async (input, init) => {
        const requestUrl = new URL(input);
        if (requestUrl.href === TOKEN_ENDPOINT) {
            options.tokenRequests?.push({ input, init });
            if (options.tokenResponseHandler) {
                return options.tokenResponseHandler(input, init);
            }
            return options.tokenResponse ?? new Response(JSON.stringify({
                token_type: "Bearer",
                id_token: makeIdToken(),
            }), {
                headers: { "Content-Type": "application/json" },
            });
        }
        if (requestUrl.origin !== UPSTREAM_ORIGIN) {
            throw new Error("Unexpected fetch destination.");
        }
        if (typeof responseOrHandler === "function") {
            return responseOrHandler(input, init);
        }
        return responseOrHandler;
    });
}

function upstreamCall(fetchMock, index = 0) {
    return fetchMock.mock.calls.filter(({ arguments: [input] }) => (
        new URL(input).origin === UPSTREAM_ORIGIN
    ))[index];
}

test("preserves path and query while forcing the fixed HTTPS origin", async (t) => {
    const worker = await loadWorker();
    const fetchMock = mockUpstream(t, new Response("ok"));
    const request = new Request(
        "https://attacker.example:9443/a//b?next=https%3A%2F%2Fevil.example",
        { headers: { Host: "evil.example:9443" } },
    );

    await invoke(worker, request);

    const [input, init] = upstreamCall(fetchMock).arguments;
    const upstreamUrl = new URL(input);
    assert.equal(upstreamUrl.origin, UPSTREAM_ORIGIN);
    assert.equal(upstreamUrl.pathname, "/a//b");
    assert.equal(upstreamUrl.search, "?next=https%3A%2F%2Fevil.example");
    assert.equal(init.headers.get("host"), null);
    assert.equal(init.cache, "no-store");
    assert.equal(init.redirect, "manual");
});

test("a double-slash path cannot replace the upstream hostname", async (t) => {
    const worker = await loadWorker();
    const fetchMock = mockUpstream(t, new Response("ok"));
    await invoke(worker, new Request(`${PUBLIC_ORIGIN}//attacker.example/path?x=1`));

    const upstreamUrl = new URL(upstreamCall(fetchMock).arguments[0]);
    assert.equal(upstreamUrl.origin, UPSTREAM_ORIGIN);
    assert.equal(upstreamUrl.pathname, "//attacker.example/path");
    assert.equal(upstreamUrl.search, "?x=1");
});

test("preserves GET and HEAD methods", async (t) => {
    const worker = await loadWorker();
    const methods = [];
    mockUpstream(t, (_input, init) => {
        methods.push(init.method);
        return new Response(null, { status: 200 });
    });

    await invoke(worker, new Request(`${PUBLIC_ORIGIN}/get`));
    await invoke(worker, new Request(`${PUBLIC_ORIGIN}/head`, { method: "HEAD" }));

    assert.deepEqual(methods, ["GET", "HEAD"]);
});

test("preserves synthetic POST request bodies", async (t) => {
    const worker = await loadWorker();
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
    const response = await invoke(worker, request);

    assert.equal(receivedBody, "field=synthetic-value");
    assert.equal(response.status, 201);
});

test("preserves cookies, content negotiation, conditionals, Origin, and Referer", async (t) => {
    const worker = await loadWorker();
    let receivedHeaders;
    mockUpstream(t, (_input, init) => {
        receivedHeaders = init.headers;
        return new Response("ok");
    });

    await invoke(worker, new Request(`${PUBLIC_ORIGIN}/`, {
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
    const worker = await loadWorker();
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

    await invoke(worker, request);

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
    assert.equal(new URL(upstreamCall(fetchMock).arguments[0]).hostname, new URL(UPSTREAM_ORIGIN).hostname);
});

test("uses manual redirects, rewrites upstream absolute locations, and preserves others", async (t) => {
    const worker = await loadWorker();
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

        const response = await invoke(worker, new Request(`${PUBLIC_ORIGIN}/redirect`));
        assert.equal(redirectMode, "manual");
        assert.equal(response.status, 302);
        assert.equal(response.headers.get("location"), expectedLocation);
        t.mock.restoreAll();
    }
});

test("does not rewrite an upstream redirect to an unapproved request hostname", async (t) => {
    const worker = await loadWorker();
    mockUpstream(t, new Response(null, {
        status: 302,
        headers: { Location: `${UPSTREAM_ORIGIN}/account` },
    }));

    const response = await invoke(worker, new Request("https://attacker.example/redirect"));
    assert.equal(response.headers.get("location"), `${PUBLIC_ORIGIN}/account`);
});

test("rewrites upstream redirects to the future production hostname", async (t) => {
    const worker = await loadWorker();
    mockUpstream(t, new Response(null, {
        status: 302,
        headers: { Location: `${UPSTREAM_ORIGIN}/account` },
    }));

    const response = await invoke(worker, new Request("https://pauleaster.dev/redirect"));
    assert.equal(response.headers.get("location"), "https://pauleaster.dev/account");
});

test("preserves Range requests and partial-content responses", async (t) => {
    const worker = await loadWorker();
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

    const response = await invoke(worker, new Request(`${PUBLIC_ORIGIN}/asset.bin`, {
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
    const worker = await loadWorker();
    for (const status of [404, 500]) {
        mockUpstream(t, new Response(`upstream-${status}`, {
            status,
            headers: { "X-Origin-Status": String(status) },
        }));
        const response = await invoke(worker, new Request(`${PUBLIC_ORIGIN}/status`));
        assert.equal(response.status, status);
        assert.equal(response.headers.get("x-origin-status"), String(status));
        assert.equal(await response.text(), `upstream-${status}`);
        t.mock.restoreAll();
    }
});

test("returns a generic no-store gateway error when fetch fails", async (t) => {
    const worker = await loadWorker();
    t.mock.method(console, "error", () => {});
    mockUpstream(t, () => {
        throw new Error("private upstream detail");
    });

    const response = await invoke(worker, new Request(`${PUBLIC_ORIGIN}/`));

    assert.equal(response.status, 502);
    assert.equal(response.headers.get("cache-control"), "no-store");
    assert.equal(response.headers.get("content-type"), "text/plain; charset=utf-8");
    assert.equal(await response.text(), "Bad Gateway");
});

test("preserves multiple Set-Cookie headers", async (t) => {
    const worker = await loadWorker();
    const headers = new Headers();
    headers.append("Set-Cookie", "session=abc; Path=/; HttpOnly; Secure; SameSite=Lax");
    headers.append("Set-Cookie", "csrf=xyz; Path=/; Secure; SameSite=Lax");
    mockUpstream(t, new Response("ok", { headers }));

    const response = await invoke(worker, new Request(`${PUBLIC_ORIGIN}/login`));

    const cookies = typeof response.headers.getSetCookie === "function"
        ? response.headers.getSetCookie()
        : response.headers.getAll("Set-Cookie");
    assert.deepEqual(cookies, [
        "session=abc; Path=/; HttpOnly; Secure; SameSite=Lax",
        "csrf=xyz; Path=/; Secure; SameSite=Lax",
    ]);
});

test("does not restore Set-Cookie when Connection nominates it as hop-by-hop", async (t) => {
    const worker = await loadWorker();
    const headers = new Headers();
    headers.append("Connection", "Set-Cookie");
    headers.append("Set-Cookie", "session=abc; Path=/; HttpOnly");
    mockUpstream(t, new Response("ok", { headers }));

    const response = await invoke(worker, new Request(`${PUBLIC_ORIGIN}/`));

    assert.equal(response.headers.get("connection"), null);
    assert.deepEqual(response.headers.getSetCookie(), []);
});

test("preserves 304 status with a null body and conditional response headers", async (t) => {
    const worker = await loadWorker();
    mockUpstream(t, new Response(null, {
        status: 304,
        headers: {
            ETag: '"cached-version"',
            "Last-Modified": "Wed, 21 Oct 2015 07:28:00 GMT",
            Vary: "Accept-Encoding",
        },
    }));

    const response = await invoke(worker, new Request(`${PUBLIC_ORIGIN}/resource`, {
        headers: { "If-None-Match": '"cached-version"' },
    }));

    assert.equal(response.status, 304);
    assert.equal(response.body, null);
    assert.equal(response.headers.get("etag"), '"cached-version"');
    assert.equal(response.headers.get("last-modified"), "Wed, 21 Oct 2015 07:28:00 GMT");
    assert.equal(response.headers.get("vary"), "Accept-Encoding");
});

test("preserves 204 status with a null body", async (t) => {
    const worker = await loadWorker();
    mockUpstream(t, new Response(null, {
        status: 204,
        headers: { "X-Operation-Status": "completed" },
    }));

    const response = await invoke(worker, new Request(`${PUBLIC_ORIGIN}/operation`, {
        method: "POST",
        body: "synthetic",
    }));

    assert.equal(response.status, 204);
    assert.equal(response.body, null);
    assert.equal(response.headers.get("x-operation-status"), "completed");
});

test("strips hop-by-hop response headers and preserves streaming bodies", async (t) => {
    const worker = await loadWorker();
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

    const response = await invoke(worker, new Request(`${PUBLIC_ORIGIN}/stream`));

    assert.equal(response.body, upstream.body);
    assert.equal(response.headers.get("connection"), null);
    assert.equal(response.headers.get("x-hop"), null);
    assert.equal(response.headers.get("x-upstream"), "keep-me");
    assert.equal(await response.text(), "chunk");
});

test("signs a JWT assertion for Google and forwards the returned ID token", async (t) => {
    const worker = await loadWorker();
    const tokenRequests = [];
    const idToken = makeIdToken();
    let serverlessAuthorization;
    mockUpstream(t, (_input, init) => {
        serverlessAuthorization = init.headers.get("x-serverless-authorization");
        return new Response("ok");
    }, {
        tokenRequests,
        tokenResponseHandler: () => new Response(JSON.stringify({
            token_type: "Bearer",
            id_token: idToken,
        }), { headers: { "Content-Type": "application/json" } }),
    });

    const response = await invoke(worker, new Request(`${PUBLIC_ORIGIN}/authenticated`));

    assert.equal(response.status, 200);
    assert.equal(tokenRequests.length, 1);
    const [{ input, init }] = tokenRequests;
    assert.equal(new URL(input).href, TOKEN_ENDPOINT);
    assert.equal(init.method, "POST");
    assert.equal(init.redirect, "manual");
    assert.equal(init.cache, "no-store");
    assert.equal(new Headers(init.headers).get("content-type"), "application/x-www-form-urlencoded");

    const form = new URLSearchParams(init.body);
    assert.equal(form.get("grant_type"), "urn:ietf:params:oauth:grant-type:jwt-bearer");
    const assertion = form.get("assertion");
    assert.ok(assertion);
    const [headerPart, claimsPart, signaturePart] = assertion.split(".");
    const header = JSON.parse(Buffer.from(headerPart, "base64url").toString("utf8"));
    const claims = JSON.parse(Buffer.from(claimsPart, "base64url").toString("utf8"));
    assert.deepEqual(header, {
        alg: "RS256",
        typ: "JWT",
        kid: "synthetic-key-id",
    });
    assert.equal(claims.iss, SERVICE_ACCOUNT_EMAIL);
    assert.equal(claims.sub, SERVICE_ACCOUNT_EMAIL);
    assert.equal(claims.aud, TOKEN_ENDPOINT);
    assert.equal(claims.target_audience, TOKEN_AUDIENCE);
    assert.ok(Number.isSafeInteger(claims.iat));
    assert.equal(claims.exp - claims.iat, 3600);

    const signatureIsValid = await crypto.subtle.verify(
        "RSASSA-PKCS1-v1_5",
        TEST_KEY_PAIR.publicKey,
        Buffer.from(signaturePart, "base64url"),
        new TextEncoder().encode(`${headerPart}.${claimsPart}`),
    );
    assert.equal(signatureIsValid, true);
    assert.equal(serverlessAuthorization, `Bearer ${idToken}`);
});

test("accepts valid private-key PEM newline and surrounding-whitespace variants", async (t) => {
    const pemWithoutTrailingNewline = TEST_PRIVATE_KEY_PEM.trimEnd();
    const pemVariants = [
        ["without trailing newline", pemWithoutTrailingNewline],
        ["with trailing newline", `${pemWithoutTrailingNewline}\n`],
        [
            "with CRLF line endings",
            `${pemWithoutTrailingNewline.replace(/\n/g, "\r\n")}\r\n`,
        ],
        ["with surrounding whitespace", ` \t\r\n${pemWithoutTrailingNewline}\r\n \t`],
    ];

    for (const [description, privateKey] of pemVariants) {
        const worker = await loadWorker();
        const fetchMock = mockUpstream(t, new Response("ok"));
        const response = await invoke(
            worker,
            new Request(`${PUBLIC_ORIGIN}/pem-variant`),
            credentialsWith({ private_key: privateKey }),
        );

        assert.equal(response.status, 200, description);
        assert.ok(upstreamCall(fetchMock), description);
        t.mock.restoreAll();
    }
});

test("reuses a valid ID token for subsequent upstream requests", async (t) => {
    const worker = await loadWorker();
    const tokenRequests = [];
    const fetchMock = mockUpstream(t, new Response("ok"), { tokenRequests });

    await invoke(worker, new Request(`${PUBLIC_ORIGIN}/first`));
    await invoke(worker, new Request(`${PUBLIC_ORIGIN}/second`));

    assert.equal(tokenRequests.length, 1);
    assert.equal(fetchMock.mock.calls.filter(({ arguments: [input] }) => (
        new URL(input).origin === UPSTREAM_ORIGIN
    )).length, 2);
});

test("refreshes an ID token before its expiration", async (t) => {
    const worker = await loadWorker();
    let now = 1_800_000_000_000;
    t.mock.method(Date, "now", () => now);
    const tokenRequests = [];
    let exchangeCount = 0;
    mockUpstream(t, new Response("ok"), {
        tokenRequests,
        tokenResponseHandler: () => {
            exchangeCount += 1;
            const nowSeconds = Math.floor(now / 1000);
            return new Response(JSON.stringify({
                token_type: "Bearer",
                id_token: makeIdToken({
                    issuedAt: nowSeconds,
                    expiration: nowSeconds + (exchangeCount === 1 ? 120 : 3600),
                }),
            }));
        },
    });

    await invoke(worker, new Request(`${PUBLIC_ORIGIN}/first`));
    now += 61_000;
    await invoke(worker, new Request(`${PUBLIC_ORIGIN}/second`));

    assert.equal(tokenRequests.length, 2);
});

test("authenticates simultaneous cache misses independently and reuses a completed token", async (t) => {
    const worker = await loadWorker();
    const tokenRequests = [];
    const authorizations = [];
    const issuedTokens = [];
    mockUpstream(t, (_input, init) => {
        authorizations.push(init.headers.get("x-serverless-authorization"));
        return new Response("ok");
    }, {
        tokenRequests,
        tokenResponseHandler: async () => {
            const requestNumber = tokenRequests.length;
            const token = makeIdToken({ subject: `synthetic-subject-${requestNumber}` });
            issuedTokens[requestNumber - 1] = token;
            await new Promise((resolve) => setTimeout(resolve, requestNumber * 10));
            return new Response(JSON.stringify({
                token_type: "Bearer",
                id_token: token,
            }));
        },
    });

    const responses = await Promise.all([
        invoke(worker, new Request(`${PUBLIC_ORIGIN}/one`)),
        invoke(worker, new Request(`${PUBLIC_ORIGIN}/two`)),
    ]);

    assert.deepEqual(responses.map(({ status }) => status), [200, 200]);
    assert.equal(tokenRequests.length, 2);
    assert.deepEqual(
        new Set(authorizations),
        new Set(issuedTokens.map((token) => `Bearer ${token}`)),
    );

    await invoke(worker, new Request(`${PUBLIC_ORIGIN}/cached`));

    assert.equal(tokenRequests.length, 2);
    assert.equal(authorizations[2], `Bearer ${issuedTokens[1]}`);
});

test("a failed concurrent acquisition does not invalidate a successful cached token", async (t) => {
    const worker = await loadWorker();
    t.mock.method(console, "error", () => {});
    const tokenRequests = [];
    const authorizations = [];
    const successfulToken = makeIdToken({ subject: "successful-acquisition" });
    const fetchMock = mockUpstream(t, (_input, init) => {
        authorizations.push(init.headers.get("x-serverless-authorization"));
        return new Response("ok");
    }, {
        tokenRequests,
        tokenResponseHandler: async () => {
            const requestNumber = tokenRequests.length;
            await new Promise((resolve) => setTimeout(resolve, requestNumber * 10));
            if (requestNumber === 1) {
                return new Response(JSON.stringify({ id_token: successfulToken }));
            }
            return new Response("synthetic token endpoint failure", { status: 500 });
        },
    });

    const responses = await Promise.all([
        invoke(worker, new Request(`${PUBLIC_ORIGIN}/success`)),
        invoke(worker, new Request(`${PUBLIC_ORIGIN}/failure`)),
    ]);

    assert.deepEqual(responses.map(({ status }) => status).sort(), [200, 502]);
    assert.equal(tokenRequests.length, 2);
    assert.equal(authorizations.length, 1);
    assert.equal(authorizations[0], `Bearer ${successfulToken}`);

    const cachedResponse = await invoke(worker, new Request(`${PUBLIC_ORIGIN}/after-failure`));

    assert.equal(cachedResponse.status, 200);
    assert.equal(tokenRequests.length, 2);
    assert.equal(authorizations[1], `Bearer ${successfulToken}`);
    assert.equal(fetchMock.mock.calls.filter(({ arguments: [input] }) => (
        new URL(input).origin === UPSTREAM_ORIGIN
    )).length, 2);
});

test("fails closed for missing or malformed service account credentials", async (t) => {
    const invalidCredentials = [
        null,
        "{malformed-json",
        JSON.stringify({
            type: "service_account",
            project_id: "synthetic-project",
            private_key_id: "synthetic-key-id",
            private_key: TEST_PRIVATE_KEY_PEM,
            client_email: "wrong-service-account@example.com",
            client_id: "123456789",
            token_uri: TOKEN_ENDPOINT,
        }),
        JSON.stringify({
            type: "service_account",
            project_id: "synthetic-project",
            private_key_id: "synthetic-key-id",
            private_key: "not-a-private-key",
            client_email: SERVICE_ACCOUNT_EMAIL,
            client_id: "123456789",
            token_uri: TOKEN_ENDPOINT,
        }),
    ];

    for (const credentials of invalidCredentials) {
        t.mock.method(console, "error", () => {});
        const worker = await loadWorker();
        const fetchMock = mockUpstream(t, new Response("should not be called"));
        const response = await invoke(
            worker,
            new Request(`${PUBLIC_ORIGIN}/protected`),
            credentials,
        );
        assert.equal(response.status, 502);
        assert.equal(await response.text(), "Bad Gateway");
        assert.equal(upstreamCall(fetchMock), undefined);
        t.mock.restoreAll();
    }
});

test("reports distinct safe diagnostics for authentication failure stages", async (t) => {
    const sensitiveMarker = "SYNTHETIC_AUTH_DIAGNOSTIC_SECRET";
    const missingClientId = JSON.parse(VALID_CREDENTIALS);
    delete missingClientId.client_id;
    const cases = [
        {
            name: "missing binding",
            credentials: null,
            expected: "AUTH_CREDENTIAL_BINDING_MISSING",
        },
        {
            name: "credential JSON parsing",
            credentials: "{SYNTHETIC_AUTH_DIAGNOSTIC_SECRET",
            expected: "AUTH_CREDENTIAL_JSON_PARSE_FAILED",
        },
        {
            name: "credential field validation",
            credentials: JSON.stringify(missingClientId),
            expected: "AUTH_CREDENTIAL_FIELDS_INVALID",
        },
        {
            name: "PEM decoding",
            credentials: credentialsWith({ private_key: sensitiveMarker }),
            expected: "AUTH_PRIVATE_KEY_PEM_DECODE_FAILED",
        },
        {
            name: "private key import",
            credentials: credentialsWith({
                private_key: "-----BEGIN PRIVATE KEY-----\nAQID\n-----END PRIVATE KEY-----",
            }),
            expected: "AUTH_PRIVATE_KEY_IMPORT_FAILED",
        },
        {
            name: "assertion signing",
            expected: "AUTH_ASSERTION_SIGN_FAILED",
            mockSigningFailure: true,
        },
        {
            name: "token endpoint network request",
            expected: "AUTH_TOKEN_ENDPOINT_NETWORK_FAILED",
            tokenResponseHandler: () => {
                throw new Error(sensitiveMarker);
            },
        },
        {
            name: "token endpoint HTTP rejection",
            expected: "AUTH_TOKEN_ENDPOINT_HTTP_REJECTED status=403",
            tokenResponse: new Response(sensitiveMarker, { status: 403 }),
        },
        {
            name: "token response JSON parsing",
            expected: "AUTH_TOKEN_RESPONSE_JSON_PARSE_FAILED",
            tokenResponse: new Response(sensitiveMarker),
        },
        {
            name: "token response fields",
            expected: "AUTH_TOKEN_RESPONSE_INVALID",
            tokenResponse: new Response(JSON.stringify([])),
        },
        {
            name: "ID token structure",
            expected: "AUTH_ID_TOKEN_STRUCTURE_INVALID",
            tokenResponse: new Response(JSON.stringify({ id_token: sensitiveMarker })),
        },
        {
            name: "ID token claim validation",
            expected: "AUTH_ID_TOKEN_CLAIM_REJECTED claim=aud",
            tokenResponse: new Response(JSON.stringify({
                id_token: makeIdToken({ audience: sensitiveMarker }),
            })),
            forbiddenLogValue: sensitiveMarker,
        },
    ];

    for (const diagnosticCase of cases) {
        const messages = captureDiagnostics(t);
        const worker = await loadWorker();
        const fetchMock = mockUpstream(t, new Response("should not be called"), {
            tokenResponse: diagnosticCase.tokenResponse,
            tokenResponseHandler: diagnosticCase.tokenResponseHandler,
        });
        if (diagnosticCase.mockSigningFailure) {
            t.mock.method(crypto.subtle, "sign", async () => {
                throw new Error(sensitiveMarker);
            });
        }

        const credentials = Object.hasOwn(diagnosticCase, "credentials")
            ? diagnosticCase.credentials
            : VALID_CREDENTIALS;
        const response = await invoke(
            worker,
            new Request(`${PUBLIC_ORIGIN}/diagnostic`),
            credentials,
        );

        assert.equal(response.status, 502, diagnosticCase.name);
        assert.equal(await response.text(), "Bad Gateway", diagnosticCase.name);
        assert.equal(messages.length, 1, diagnosticCase.name);
        assert.ok(messages[0].includes(diagnosticCase.expected), diagnosticCase.name);
        assert.ok(!messages[0].includes(sensitiveMarker), diagnosticCase.name);
        assert.ok(!messages[0].includes("Error:"), diagnosticCase.name);
        assert.equal(upstreamCall(fetchMock), undefined, diagnosticCase.name);
        t.mock.restoreAll();
    }
});

test("fails closed on token endpoint errors and does not follow redirects", async (t) => {
    const worker = await loadWorker();
    t.mock.method(console, "error", () => {});
    const tokenRequests = [];
    const fetchMock = mockUpstream(t, new Response("should not be called"), {
        tokenRequests,
        tokenResponse: new Response("sensitive token endpoint detail", {
            status: 302,
            headers: { Location: "https://attacker.example/token" },
        }),
    });

    const response = await invoke(worker, new Request(`${PUBLIC_ORIGIN}/protected`));

    assert.equal(response.status, 502);
    assert.equal(await response.text(), "Bad Gateway");
    assert.equal(tokenRequests.length, 1);
    assert.equal(tokenRequests[0].init.redirect, "manual");
    assert.equal(upstreamCall(fetchMock), undefined);
});

test("rejects missing, malformed, expired, and incorrectly scoped ID tokens", async (t) => {
    const invalidTokenResponses = [
        {},
        { id_token: "not-a-jwt" },
        {
            id_token: makeIdToken({
                audience: "https://attacker.example",
            }),
        },
        {
            id_token: makeIdToken({
                expiration: Math.floor(Date.now() / 1000) - 1,
            }),
        },
        {
            id_token: makeIdToken({
                issuer: "https://attacker.example",
            }),
        },
    ];

    for (const tokenResponse of invalidTokenResponses) {
        t.mock.method(console, "error", () => {});
        const worker = await loadWorker();
        const fetchMock = mockUpstream(t, new Response("should not be called"), {
            tokenResponse: new Response(JSON.stringify(tokenResponse)),
        });
        const response = await invoke(worker, new Request(`${PUBLIC_ORIGIN}/protected`));
        assert.equal(response.status, 502);
        assert.equal(await response.text(), "Bad Gateway");
        assert.equal(upstreamCall(fetchMock), undefined);
        t.mock.restoreAll();
    }
});

test("replaces client serverless authorization and preserves application authorization", async (t) => {
    const worker = await loadWorker();
    let receivedHeaders;
    const token = makeIdToken();
    mockUpstream(t, (_input, init) => {
        receivedHeaders = init.headers;
        return new Response("ok");
    }, {
        tokenResponse: new Response(JSON.stringify({ id_token: token })),
    });

    const response = await invoke(worker, new Request(`${PUBLIC_ORIGIN}/auth`, {
        headers: {
            Authorization: "Bearer application-token",
            "X-Serverless-Authorization": "Bearer attacker-token",
        },
    }));

    assert.equal(response.status, 200);
    assert.equal(receivedHeaders.get("authorization"), "Bearer application-token");
    assert.equal(receivedHeaders.get("x-serverless-authorization"), `Bearer ${token}`);
});

test("does not expose credentials, tokens, or token endpoint details in errors or logs", async (t) => {
    const worker = await loadWorker();
    const sensitiveCredential = "SYNTHETIC_PRIVATE_CREDENTIAL_MARKER";
    const sensitiveEndpointDetail = "SYNTHETIC_TOKEN_RESPONSE_MARKER";
    const loggedValues = [];
    t.mock.method(console, "error", (...values) => {
        loggedValues.push(values.join(" "));
    });
    const fetchMock = mockUpstream(t, new Response("should not be called"), {
        tokenResponse: new Response(sensitiveEndpointDetail, { status: 500 }),
    });
    const malformedCredentials = JSON.stringify({
        type: "service_account",
        project_id: "synthetic-project",
        private_key_id: "synthetic-key-id",
        private_key: sensitiveCredential,
        client_email: SERVICE_ACCOUNT_EMAIL,
        client_id: "123456789",
        token_uri: TOKEN_ENDPOINT,
    });

    const invalidCredentialResponse = await invoke(
        worker,
        new Request(`${PUBLIC_ORIGIN}/invalid-credential`),
        malformedCredentials,
    );
    assert.equal(invalidCredentialResponse.status, 502);
    assert.equal(await invalidCredentialResponse.text(), "Bad Gateway");
    assert.equal(upstreamCall(fetchMock), undefined);

    t.mock.restoreAll();
    const workerForEndpointFailure = await loadWorker();
    const endpointLogs = [];
    t.mock.method(console, "error", (...values) => {
        endpointLogs.push(values.join(" "));
    });
    const endpointFetchMock = mockUpstream(
        t,
        new Response("should not be called"),
        {
            tokenResponse: new Response(sensitiveEndpointDetail, { status: 500 }),
        },
    );
    const endpointResponse = await invoke(
        workerForEndpointFailure,
        new Request(`${PUBLIC_ORIGIN}/token-failure`),
    );
    assert.equal(endpointResponse.status, 502);
    assert.equal(await endpointResponse.text(), "Bad Gateway");
    assert.equal(upstreamCall(endpointFetchMock), undefined);
    assert.ok(!loggedValues.join(" ").includes(sensitiveCredential));
    assert.ok(!endpointLogs.join(" ").includes(sensitiveEndpointDetail));
    assert.ok(!endpointLogs.join(" ").includes("assertion"));
});
