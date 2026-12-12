function reply(data, status = 200) {
  return new Response(JSON.stringify(data), {
    status,
    headers: {
      "content-type": "application/json; charset=utf-8",
      "cache-control": "private, no-store",
      "x-content-type-options": "nosniff",
    },
  });
}

function contentType(key) {
  if (key.endsWith(".json")) return "application/json; charset=utf-8";
  if (key.endsWith(".pmtiles")) return "application/octet-stream";
  if (key.endsWith(".zip")) return "application/zip";
  if (key.endsWith(".gz")) return "application/gzip";
  return "application/octet-stream";
}

function unsatisfiable(size) {
  return new Response(null, {
    status: 416,
    headers: { "content-range": `bytes */${size}`, "accept-ranges": "bytes" },
  });
}

// PMTiles đọc tệp bằng range request, nên phải trả 206 kèm content-range.
function rangeFor(value, size) {
  if (!value) return { kind: "full" };
  const match = /^bytes=(\d*)-(\d*)$/.exec(value.trim());
  if (!match) return { kind: "invalid" };
  let start = match[1] === "" ? null : Number(match[1]);
  let end = match[2] === "" ? null : Number(match[2]);
  if (start === null && end === null) return { kind: "invalid" };
  if (start === null) {
    start = Math.max(0, size - end);
    end = size - 1;
  } else if (end === null || end >= size) {
    end = size - 1;
  }
  if (start >= size || start > end) return { kind: "invalid" };
  return { kind: "range", offset: start, length: end - start + 1, start, end };
}

async function serveObject(request, env, key) {
  const head = await env.MAPS.head(key);
  if (!head) return reply({ error: "not_found" }, 404);

  // R2 thường cung cấp httpEtag; fallback ổn định để HEAD và mọi Range
  // response luôn trả cùng một ETag nếu metadata của object không có giá trị đó.
  const etag = head.httpEtag || head.etag ||
    '"r2-' + head.size + '-' + (head.uploaded ? head.uploaded.getTime() : 0) + '"';
  const headers = new Headers({
    "accept-ranges": "bytes",
    "content-type": contentType(key),
    "cache-control": "private, no-store",
    "x-content-type-options": "nosniff",
    "content-length": String(head.size),
    "etag": etag,
  });
  if (request.method === "HEAD") return new Response(null, { headers });

  const range = rangeFor(request.headers.get("range"), head.size);
  if (range.kind === "invalid") return unsatisfiable(head.size);

  const object =
    range.kind === "range"
      ? await env.MAPS.get(key, { range: { offset: range.offset, length: range.length } })
      : await env.MAPS.get(key);
  if (!object) return reply({ error: "not_found" }, 404);

  if (range.kind === "range") {
    headers.set("content-range", `bytes ${range.start}-${range.end}/${head.size}`);
    headers.set("content-length", String(range.length));
  }
  // Không ghi đè bằng undefined: ETag phải giống HEAD và mọi Range response.
  if (object.httpEtag || object.etag) headers.set("etag", object.httpEtag || object.etag);
  return new Response(object.body, { status: range.kind === "range" ? 206 : 200, headers });
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);

    // Trang ứng dụng: công khai, chỉ là giao diện, không chứa dữ liệu bản đồ.
    if (
      (request.method === "GET" || request.method === "HEAD") &&
      (url.pathname === "/" || url.pathname === "/index.html")
    ) {
      const page = await env.MAPS.get("app/index.html");
      if (!page) return reply({ error: "app_not_published" }, 404);
      return new Response(page.body, {
        headers: {
          "content-type": "text/html; charset=utf-8",
          "cache-control": "no-cache",
          "x-content-type-options": "nosniff",
        },
      });
    }

    if (request.method === "GET" && url.pathname === "/health") {
      return reply({
        ok: true,
        service: "vietnam-offline-map-api",
        authConfigured: !!env.MAP_API_TOKEN,
      });
    }

    if (!env.MAP_API_TOKEN || request.headers.get("authorization") !== `Bearer ${env.MAP_API_TOKEN}`) {
      return reply({ error: "unauthorized" }, 401);
    }
    if (request.method !== "GET" && request.method !== "HEAD") {
      return reply({ error: "method_not_allowed" }, 405);
    }

    if (url.pathname === "/catalog") return serveObject(request, env, "catalog.json");

    if (url.pathname.startsWith("/objects/")) {
      const key = decodeURIComponent(url.pathname.slice(9));
      if (!key || key.includes("..") || key.startsWith("/")) return reply({ error: "not_found" }, 404);
      return serveObject(request, env, key);
    }

    return reply({ error: "not_found" }, 404);
  },
};
