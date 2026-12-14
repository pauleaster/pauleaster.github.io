const UPSTREAM_ORIGIN = new URL(
    "https://website-1065889383082.australia-southeast2.run.app",
);
const TEMPORARY_PUBLIC_ORIGIN = "https://website.paul-john-easter.workers.dev";
const PUBLIC_ORIGINS = new Set([
    TEMPORARY_PUBLIC_ORIGIN,
    "https://pauleaster.dev",
]);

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
    async fetch(request) {
        const incomingUrl = new URL(request.url);
        const upstreamUrl = new URL(UPSTREAM_ORIGIN);
        upstreamUrl.pathname = incomingUrl.pathname;
        upstreamUrl.search = incomingUrl.search;

        const init = {
            method: request.method,
            headers: forwardRequestHeaders(request.headers),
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
        } catch (error) {
            console.error("Cloud Run upstream request failed.", error);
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
