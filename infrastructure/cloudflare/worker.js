const UPSTREAM_ORIGIN = new URL(
    "https://website-1065889383082.australia-southeast2.run.app",
);
const TEMPORARY_PUBLIC_ORIGIN = "https://website.paul-john-easter.workers.dev";
const PUBLIC_ORIGINS = new Set([
    TEMPORARY_PUBLIC_ORIGIN,
    "https://pauleaster.dev",
]);
const INVOKER_SERVICE_ACCOUNT_EMAIL =
    "website-invoker@pauleaster-website.iam.gserviceaccount.com";
const TOKEN_ENDPOINT = "https://oauth2.googleapis.com/token";
const TOKEN_AUDIENCE = "https://website-gxlzo3ncua-km.a.run.app";
const TOKEN_REFRESH_MARGIN_SECONDS = 60;

// Secret bindings are fixed per deployed Worker version; rotate by deploying a new version.
let cachedSigningKey;
let cachedSigningKeyId;
let cachedIdToken;

const HOP_BY_HOP_HEADERS = new Set([
    "connection",
    "keep-alive",
    "proxy-authenticate",
    "proxy-authorization",
    "proxy-connection",
    "te",
    "trailer",
    "transfer-encoding",
    "upgrade",
]);

const UNTRUSTED_FORWARDING_HEADERS = new Set([
    "cf-connecting-ip",
    "cf-connecting-ipv6",
    "forwarded",
    "true-client-ip",
    "x-client-ip",
    "x-real-ip",
]);

function base64UrlEncode(value) {
    const bytes = typeof value === "string"
        ? new TextEncoder().encode(value)
        : value;
    let binary = "";
    for (let offset = 0; offset < bytes.length; offset += 0x8000) {
        binary += String.fromCharCode(...bytes.subarray(offset, offset + 0x8000));
    }
    return btoa(binary)
        .replace(/\+/g, "-")
        .replace(/\//g, "_")
        .replace(/=+$/g, "");
}

function base64UrlDecode(value) {
    if (typeof value !== "string" || !/^[A-Za-z0-9_-]+$/.test(value)) {
        throw new Error("Invalid JWT encoding.");
    }
    const base64 = value.replace(/-/g, "+").replace(/_/g, "/");
    const binary = atob(base64 + "=".repeat((4 - base64.length % 4) % 4));
    return Uint8Array.from(binary, (character) => character.charCodeAt(0));
}

function decodeJwtObject(segment) {
    const decoded = JSON.parse(new TextDecoder().decode(base64UrlDecode(segment)));
    if (decoded === null || typeof decoded !== "object" || Array.isArray(decoded)) {
        throw new Error("Invalid JWT claims.");
    }
    return decoded;
}

function readServiceAccountCredentials(source) {
    let credentials;
    try {
        credentials = JSON.parse(source);
    } catch {
        throw new Error("Invalid service account credentials.");
    }

    if (
        credentials === null
        || typeof credentials !== "object"
        || credentials.type !== "service_account"
        || credentials.client_email !== INVOKER_SERVICE_ACCOUNT_EMAIL
        || typeof credentials.project_id !== "string"
        || credentials.project_id.length === 0
        || typeof credentials.client_id !== "string"
        || credentials.client_id.length === 0
        || typeof credentials.private_key_id !== "string"
        || credentials.private_key_id.length === 0
        || typeof credentials.private_key !== "string"
        || credentials.token_uri !== TOKEN_ENDPOINT
    ) {
        throw new Error("Invalid service account credentials.");
    }

    const pem = /^-----BEGIN PRIVATE KEY-----\s*([A-Za-z0-9+/=\s]+?)\s*-----END PRIVATE KEY-----$/
        .exec(credentials.private_key);
    if (!pem) throw new Error("Invalid service account private key.");

    const encodedKey = pem[1].replace(/\s/g, "");
    if (!/^[A-Za-z0-9+/]+={0,2}$/.test(encodedKey) || encodedKey.length % 4 !== 0) {
        throw new Error("Invalid service account private key.");
    }
    const binaryKey = atob(encodedKey);
    const keyBytes = Uint8Array.from(binaryKey, (character) => character.charCodeAt(0));

    return {
        clientEmail: credentials.client_email,
        privateKeyId: credentials.private_key_id,
        privateKeyBytes: keyBytes,
    };
}

async function importSigningKey(credentials) {
    if (cachedSigningKey && cachedSigningKeyId === credentials.privateKeyId) {
        return cachedSigningKey;
    }

    const key = await crypto.subtle.importKey(
        "pkcs8",
        credentials.privateKeyBytes,
        { name: "RSASSA-PKCS1-v1_5", hash: "SHA-256" },
        false,
        ["sign"],
    );
    cachedSigningKey = key;
    cachedSigningKeyId = credentials.privateKeyId;
    return key;
}

async function createSignedAssertion(credentials, signingKey, nowSeconds) {
    const header = base64UrlEncode(JSON.stringify({
        alg: "RS256",
        typ: "JWT",
        kid: credentials.privateKeyId,
    }));
    const claims = base64UrlEncode(JSON.stringify({
        iss: credentials.clientEmail,
        sub: credentials.clientEmail,
        aud: TOKEN_ENDPOINT,
        iat: nowSeconds,
        exp: nowSeconds + 3600,
        target_audience: TOKEN_AUDIENCE,
    }));
    const signingInput = `${header}.${claims}`;
    const signature = await crypto.subtle.sign(
        "RSASSA-PKCS1-v1_5",
        signingKey,
        new TextEncoder().encode(signingInput),
    );
    return `${signingInput}.${base64UrlEncode(new Uint8Array(signature))}`;
}

function validateIdToken(token, nowSeconds) {
    if (typeof token !== "string") throw new Error("Missing Google ID token.");
    const parts = token.split(".");
    if (parts.length !== 3 || parts.some((part) => part.length === 0)) {
        throw new Error("Malformed Google ID token.");
    }

    const header = decodeJwtObject(parts[0]);
    const claims = decodeJwtObject(parts[1]);
    base64UrlDecode(parts[2]);

    if (
        header.alg !== "RS256"
        || (header.typ !== undefined && header.typ !== "JWT")
        || !["https://accounts.google.com", "accounts.google.com"].includes(claims.iss)
        || claims.aud !== TOKEN_AUDIENCE
        || typeof claims.sub !== "string"
        || claims.sub.length === 0
        || !Number.isSafeInteger(claims.iat)
        || claims.iat > nowSeconds + 60
        || !Number.isSafeInteger(claims.exp)
        || claims.exp <= nowSeconds + TOKEN_REFRESH_MARGIN_SECONDS
        || claims.exp <= claims.iat
    ) {
        throw new Error("Invalid Google ID token claims.");
    }

    return { value: token, expiresAt: claims.exp };
}

async function acquireIdToken(source) {
    const credentials = readServiceAccountCredentials(source);
    const signingKey = await importSigningKey(credentials);
    const nowSeconds = Math.floor(Date.now() / 1000);
    const assertion = await createSignedAssertion(credentials, signingKey, nowSeconds);
    const response = await fetch(TOKEN_ENDPOINT, {
        method: "POST",
        headers: { "Content-Type": "application/x-www-form-urlencoded" },
        body: new URLSearchParams({
            grant_type: "urn:ietf:params:oauth:grant-type:jwt-bearer",
            assertion,
        }),
        redirect: "manual",
        cache: "no-store",
    });
    if (response.status !== 200) {
        throw new Error("Google token exchange failed.");
    }

    const tokenResponse = await response.json();
    if (
        tokenResponse === null
        || typeof tokenResponse !== "object"
        || Array.isArray(tokenResponse)
        || (tokenResponse.token_type !== undefined && tokenResponse.token_type !== "Bearer")
    ) {
        throw new Error("Invalid Google token response.");
    }
    return validateIdToken(tokenResponse.id_token, Math.floor(Date.now() / 1000));
}

async function getIdToken(source) {
    if (typeof source !== "string" || source.length === 0) {
        throw new Error("Google service account credentials are unavailable.");
    }

    const nowSeconds = Math.floor(Date.now() / 1000);
    if (cachedIdToken && cachedIdToken.expiresAt - nowSeconds > TOKEN_REFRESH_MARGIN_SECONDS) {
        return cachedIdToken.value;
    }

    const token = await acquireIdToken(source);
    cachedIdToken = token;
    return token.value;
}

function hopByHopHeaders(headers) {
    const excluded = new Set(HOP_BY_HOP_HEADERS);
    for (const token of (headers.get("connection") ?? "").split(",")) {
        const name = token.trim().toLowerCase();
        if (name) excluded.add(name);
    }
    return excluded;
}

function forwardRequestHeaders(headers) {
    const forwarded = new Headers(headers);
    const excluded = hopByHopHeaders(forwarded);

    for (const name of Array.from(forwarded.keys())) {
        const normalized = name.toLowerCase();
        if (
            excluded.has(normalized)
            || UNTRUSTED_FORWARDING_HEADERS.has(normalized)
            || normalized.startsWith("x-forwarded-")
            || normalized === "host"
            || normalized === "x-serverless-authorization"
        ) {
            forwarded.delete(name);
        }
    }

    return forwarded;
}

function responseSetCookies(headers) {
    if (typeof headers.getSetCookie === "function") {
        return headers.getSetCookie();
    }
    if (typeof headers.getAll === "function") {
        return headers.getAll("Set-Cookie");
    }
    const cookie = headers.get("Set-Cookie");
    return cookie === null ? [] : [cookie];
}

function forwardResponseHeaders(headers) {
    const forwarded = new Headers();
    const excluded = hopByHopHeaders(headers);

    for (const [name, value] of headers) {
        const normalized = name.toLowerCase();
        if (normalized !== "set-cookie" && !excluded.has(normalized)) {
            forwarded.append(name, value);
        }
    }

    if (!excluded.has("set-cookie")) {
        for (const cookie of responseSetCookies(headers)) {
            forwarded.append("Set-Cookie", cookie);
        }
    }

    return forwarded;
}

function publicOriginFor(requestUrl) {
    return PUBLIC_ORIGINS.has(requestUrl.origin)
        ? requestUrl.origin
        : TEMPORARY_PUBLIC_ORIGIN;
}

function rewriteLocation(location, publicOrigin) {
    if (!location) return location;

    const hasAuthority = location.startsWith("//");
    const isAbsoluteUrl = /^[a-z][a-z\d+.-]*:/i.test(location);
    if (!hasAuthority && !isAbsoluteUrl) return location;

    let destination;
    try {
        destination = new URL(location, UPSTREAM_ORIGIN);
    } catch {
        return location;
    }
    if (destination.origin !== UPSTREAM_ORIGIN.origin) return location;

    const rewritten = new URL(publicOrigin);
    rewritten.pathname = destination.pathname;
    rewritten.search = destination.search;
    rewritten.hash = destination.hash;
    return rewritten.toString();
}

function gatewayError() {
    return new Response("Bad Gateway", {
        status: 502,
        headers: {
            "Cache-Control": "no-store",
            "Content-Type": "text/plain; charset=utf-8",
        },
    });
}

export default {
    async fetch(request, env) {
        let idToken;
        try {
            idToken = await getIdToken(env?.GCP_INVOKER_CREDENTIALS);
        } catch {
            console.error("Cloud Run authentication failed.");
            return gatewayError();
        }

        const incomingUrl = new URL(request.url);
        const upstreamUrl = new URL(UPSTREAM_ORIGIN);
        upstreamUrl.pathname = incomingUrl.pathname;
        upstreamUrl.search = incomingUrl.search;

        const requestHeaders = forwardRequestHeaders(request.headers);
        requestHeaders.set("X-Serverless-Authorization", `Bearer ${idToken}`);
        const init = {
            method: request.method,
            headers: requestHeaders,
            redirect: "manual",
            cache: "no-store",
        };
        if (request.method !== "GET" && request.method !== "HEAD" && request.body !== null) {
            init.body = request.body;
            init.duplex = "half";
        }

        let upstreamResponse;
        try {
            upstreamResponse = await fetch(upstreamUrl, init);
        } catch {
            console.error("Cloud Run upstream request failed.");
            return gatewayError();
        }

        const responseHeaders = forwardResponseHeaders(upstreamResponse.headers);
        const location = responseHeaders.get("Location");
        if (location !== null) {
            responseHeaders.set(
                "Location",
                rewriteLocation(location, publicOriginFor(incomingUrl)),
            );
        }

        return new Response(upstreamResponse.body, {
            status: upstreamResponse.status,
            statusText: upstreamResponse.statusText,
            headers: responseHeaders,
        });
    },
};
