// Voice: "cancel my gym" in, agent questions and results spoken out.
// ElevenLabs (via our backend) when configured; otherwise the browser's own speech APIs.
(() => {
  const btn = document.getElementById("btn-voice");
  const bubble = document.getElementById("voice-bubble");
  const Rec = window.SpeechRecognition || window.webkitSpeechRecognition;
  const useEleven = () => !!cfg?.voice;

  // ---- speaking, queued so parallel agents don't talk over each other ----
  let queue = Promise.resolve();
  const sayBrowser = (text) => new Promise((done) => {
    if (!("speechSynthesis" in window)) return done();
    const u = new SpeechSynthesisUtterance(text);
    u.lang = "en-GB"; u.rate = 1.05; u.onend = u.onerror = done;
    speechSynthesis.speak(u);
  });
  const sayEleven = (text) => new Promise((done) => {
    const a = new Audio("/api/voice/say?text=" + encodeURIComponent(text));
    a.onended = done;
    a.onerror = () => sayBrowser(text).then(done);
    a.play().catch(() => sayBrowser(text).then(done));
  });
  speak = (text) => { if (!text) return; queue = queue.then(() => (useEleven() ? sayEleven(text) : sayBrowser(text))); };

  // ---- listening ----
  function show(html, ms = 6000) {
    bubble.innerHTML = html; bubble.hidden = false;
    clearTimeout(show._t); show._t = setTimeout(() => (bubble.hidden = true), ms);
  }
  function handled(r) {
    show(`<b>“${esc(r.text)}”</b><br>${esc(r.reply)}`);
    speak(r.reply);
  }
  function idle() { btn.classList.remove("listening"); btn.textContent = "Speak"; btn.disabled = false; }

  let rec = null, chunks = [];
  async function listenEleven() {
    if (rec && rec.state === "recording") return rec.stop();
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    rec = new MediaRecorder(stream); chunks = [];
    rec.ondataavailable = (e) => chunks.push(e.data);
    rec.onstop = async () => {
      stream.getTracks().forEach((t) => t.stop());
      btn.textContent = "Thinking…"; btn.disabled = true;
      const fd = new FormData(); fd.append("file", new Blob(chunks, { type: rec.mimeType }), "speech.webm");
      try { handled(await api("/api/voice/listen", { method: "POST", body: fd })); }
      catch (x) { show(esc(x.message)); }
      idle();
    };
    rec.start();
    btn.classList.add("listening"); btn.textContent = "Listening… click to send";
    setTimeout(() => rec?.state === "recording" && rec.stop(), 6000);
  }
  function listenBrowser() {
    const r = new Rec(); r.lang = "en-GB"; r.interimResults = false; r.maxAlternatives = 1;
    r.onresult = async (e) => {
      const text = e.results[0][0].transcript;
      try { handled(await api("/api/voice/command", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text }) })); }
      catch (x) { show(esc(x.message)); }
    };
    r.onerror = (e) => show(e.error === "not-allowed" ? "Allow microphone access to use voice." : "Didn't catch that. Try again.");
    r.onend = idle;
    r.start();
    btn.classList.add("listening"); btn.textContent = "Listening…";
  }

  async function init() {
    for (let i = 0; i < 50 && !cfg; i++) await new Promise((r) => setTimeout(r, 100));
    if (!useEleven() && !Rec) return; // no way to listen
    btn.hidden = false;
    btn.title = useEleven() ? "Click, say “cancel my gym”, click again (ElevenLabs)" : "Click and say “cancel my gym”";
    btn.onclick = () => Promise.resolve().then(() => (useEleven() ? listenEleven() : listenBrowser()))
      .catch((x) => { show(esc(x.message)); idle(); });
  }
  init();
})();
