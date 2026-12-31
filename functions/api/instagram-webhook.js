const VERSION = "v26.0";
const encoder = new TextEncoder();

function json(data, status = 200) {
  return new Response(JSON.stringify(data), {
    status,
    headers: { "content-type": "application/json; charset=utf-8", "cache-control": "no-store" }
  });
}

function safeEqual(a, b) {
  if (a.length !== b.length) return false;
  let diff = 0;
  for (let i = 0; i < a.length; i++) diff |= a.charCodeAt(i) ^ b.charCodeAt(i);
  return diff === 0;
}

async function hmacHex(secret, body) {
  const key = await crypto.subtle.importKey("raw", encoder.encode(secret), { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  const signature = await crypto.subtle.sign("HMAC", key, encoder.encode(body));
  return [...new Uint8Array(signature)].map(x => x.toString(16).padStart(2, "0")).join("");
}

function classify(text = "") {
  const t = text.toLowerCase();
  if (/(كذاب|نصاب|احتيال|شكوى|مشكلة|خراب|کار نمی.?کنه|قطع می.?شه|شکایت|کلاهبرداری|scam|fraud|complaint|broken|doesn.?t work)/i.test(t)) return "complaint";
  if (/(سب|لعن|حمار|كلب|غبي|احمق|توهین|فحش|fuck|idiot|stupid)/i.test(t)) return "abuse";
  if (/(شراء|اشتراك|اشتراک|خرید|قیمت|بكم|چنده|price|buy|purchase|subscription)/i.test(t)) return "purchase";
  if (/(https?:\/\/|t\.me\/|bit\.ly\/|telegram\.me\/)/i.test(t)) return "spam";
  return "normal";
}

function isPersian(text = "") {
  return /[\u0600-\u06FF]/.test(text);
}
function isAhwazi(text = "") {
  return /(شلون|شنو|هلا|شلونك|شخبارك|حبيبي|حياك|نورت|تريد|مو)/.test(text);
}

function replyFor(text, channel) {
  if (isAhwazi(text)) {
    return channel === "comment"
      ? "هلا بيك، نورتنا ❤️ تسلم على تعليقك."
      : "هلا بيك ❤️ نورت الخاص. اكتب سؤالك وراح نساعدك.";
  }
  if (isPersian(text)) {
    return channel === "comment"
      ? "ممنون از همراهیت ❤️ خوشحالیم که کنار مایی."
      : "سلام، خوش اومدی ❤️ پیامت رسید؛ سؤالت رو بنویس تا راهنمایی‌ات کنیم.";
  }
  return channel === "comment"
    ? "Thanks for being here! ❤️"
    : "Hi! Thanks for your message. Send us your question and we'll help.";
}

async function graphPost(path, token, payload) {
  const response = await fetch("https://graph.instagram.com/" + VERSION + "/" + path, {
    method: "POST",
    headers: { authorization: "Bearer " + token, "content-type": "application/json" },
    body: JSON.stringify(payload)
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error("Instagram Graph API " + response.status + ": " + JSON.stringify(data).slice(0, 500));
  return data;
}

async function alreadyProcessed(env, eventId) {
  const row = await env.DB.prepare("SELECT event_id FROM instagram_reply_events WHERE event_id = ?").bind(eventId).first();
  return Boolean(row);
}
async function record(env, eventId, channel, category, status, note = "") {
  await env.DB.prepare(
    "INSERT OR IGNORE INTO instagram_reply_events(event_id, channel, category, status, note, created_at) VALUES(?,?,?,?,?,?)"
  ).bind(eventId, channel, category, status, note.slice(0, 500), new Date().toISOString()).run();
}

async function handleComment(change, env) {
  const value = change.value || {};
  const id = value.comment_id || value.id;
  const text = String(value.text || "");
  const username = String((value.from || {}).username || "").toLowerCase();
  if (!id || username === "alitamim8") return;
  const eventId = "comment:" + id;
  if (await alreadyProcessed(env, eventId)) return;
  const category = classify(text);
  if (category !== "normal") {
    await record(env, eventId, "comment", category, "needs_review", "No automatic reply sent.");
    return;
  }
  const reply = replyFor(text, "comment");
  try {
    await graphPost(id + "/replies", env.IG_ACCESS_TOKEN, { message: reply });
    await record(env, eventId, "comment", category, "replied");
  } catch (error) {
    await record(env, eventId, "comment", category, "failed", error.message);
    throw error;
  }
}

async function handleMessage(event, env) {
  const message = event.message || {};
  const sender = event.sender || {};
  if (!message.mid || !sender.id || message.is_echo || !message.text) return;
  const eventId = "dm:" + message.mid;
  if (await alreadyProcessed(env, eventId)) return;
  const text = String(message.text);
  const category = classify(text);
  if (category !== "normal") {
    await record(env, eventId, "dm", category, "needs_review", "No automatic reply sent.");
    return;
  }
  const reply = replyFor(text, "dm");
  try {
    await graphPost("me/messages", env.IG_ACCESS_TOKEN, {
      recipient: { id: sender.id },
      message: { text: reply }
    });
    await record(env, eventId, "dm", category, "replied");
  } catch (error) {
    await record(env, eventId, "dm", category, "failed", error.message);
    throw error;
  }
}

export async function onRequest({ request, env }) {
  const url = new URL(request.url);
  if (request.method === "GET") {
    const mode = url.searchParams.get("hub.mode");
    const token = url.searchParams.get("hub.verify_token");
    const challenge = url.searchParams.get("hub.challenge");
    if (mode === "subscribe" && env.META_VERIFY_TOKEN && safeEqual(token || "", env.META_VERIFY_TOKEN)) {
      return new Response(challenge || "", { status: 200, headers: { "content-type": "text/plain" } });
    }
    return json({ ok: true, service: "ALi-Aigent Instagram webhook" });
  }
  if (request.method !== "POST") return json({ error: "Method not allowed" }, 405);
  if (!env.DB || !env.META_APP_SECRET || !env.IG_ACCESS_TOKEN) return json({ error: "Webhook secrets or D1 binding are not configured." }, 503);

  const raw = await request.text();
  const signature = request.headers.get("x-hub-signature-256") || "";
  const expected = "sha256=" + await hmacHex(env.META_APP_SECRET, raw);
  if (!safeEqual(signature, expected)) return json({ error: "Invalid signature" }, 401);

  let payload;
  try { payload = JSON.parse(raw); } catch { return json({ error: "Invalid JSON" }, 400); }
  if (payload.object !== "instagram") return json({ received: true, ignored: true });

  const errors = [];
  for (const entry of payload.entry || []) {
    for (const change of entry.changes || []) {
      if (change.field === "comments") {
        try { await handleComment(change, env); } catch (e) { errors.push(e.message); }
      }
    }
    for (const event of entry.messaging || []) {
      try { await handleMessage(event, env); } catch (e) { errors.push(e.message); }
    }
  }
  return json({ received: true, errors });
}
