(() => {
  const parentOrigin = new URL(document.referrer || location.href).origin;
  const control = document.getElementById("som");
  const volume = document.getElementById("volume");
  const status = document.getElementById("status");
  let context;
  let active = false;
  let seen;

  function send(type, payload = {}) {
    window.parent.postMessage({isStreamlitMessage: true, type, ...payload}, parentOrigin);
  }

  function tocar() {
    const intensidade = Number(volume.value) / 100;
    if (!context || context.state !== "running" || intensidade === 0) return;
    [660, 880].forEach((frequency, index) => {
      const inicio = context.currentTime + index * 0.16;
      const oscilador = context.createOscillator();
      const ganho = context.createGain();
      oscilador.frequency.value = frequency;
      ganho.gain.setValueAtTime(0, inicio);
      ganho.gain.linearRampToValueAtTime(intensidade * 0.18, inicio + 0.025);
      ganho.gain.linearRampToValueAtTime(0, inicio + 0.13);
      oscilador.connect(ganho);
      ganho.connect(context.destination);
      oscilador.start(inicio);
      oscilador.stop(inicio + 0.14);
    });
  }

  control.onclick = async () => {
    if (!active) {
      try {
        context ||= new window.AudioContext();
        await context.resume();
        if (context.state !== "running") throw new Error("Áudio indisponível");
      } catch {
        status.textContent = "O navegador não liberou o som.";
        return;
      }
    }
    active = !active;
    control.textContent = active ? "Desativar som dos avisos" : "Ativar som dos avisos";
    control.setAttribute("aria-pressed", String(active));
    status.textContent = "";
    if (active) tocar();
  };

  window.addEventListener("message", event => {
    if (event.source !== window.parent || event.origin !== parentOrigin ||
        event.data?.type !== "streamlit:render") return;
    const ids = event.data.args.ids;
    if (seen) {
      if (active && ids.some((id, index) => id > seen[index])) tocar();
      ids.forEach((id, index) => { seen[index] = Math.max(seen[index], id); });
    } else {
      seen = ids.slice();
    }
  });
  new ResizeObserver(() => {
    send("streamlit:setFrameHeight", {height: document.querySelector("main").offsetHeight + 4});
  }).observe(document.querySelector("main"));
  send("streamlit:componentReady", {apiVersion: 1});
})();
