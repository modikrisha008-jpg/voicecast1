(() => {
  const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  let activeRecognition = null;
  let activeButton = null;

  document.querySelectorAll("[data-voice-start]").forEach((button) => {
    button.addEventListener("click", () => {
      const target = document.getElementById(button.dataset.voiceStart);
      const status = document.querySelector("[data-voice-status]");
      const stop = document.querySelector("[data-voice-stop]");
      if (!target) return;
      if (!SpeechRecognition) {
        if (status) status.textContent = "Voice input is not supported here. You can type your idea instead.";
        return;
      }
      if (activeRecognition) {
        activeRecognition.stop();
        return;
      }
      const recognition = new SpeechRecognition();
      const languageSelect = document.getElementById("id_language");
      const lang = languageSelect?.value || "Hinglish";
      recognition.lang = lang === "Hindi" ? "hi-IN" : lang === "English" ? "en-IN" : "en-IN";
      recognition.continuous = true;
      recognition.interimResults = true;
      const startingText = target.value.trim();
      let finalText = "";
      activeRecognition = recognition;
      activeButton = button;
      button.classList.add("is-recording");
      button.setAttribute("aria-pressed", "true");
      if (status) status.textContent = "Listening… tap the mic again to stop";
      if (stop) stop.classList.remove("d-none");
      recognition.onresult = (event) => {
        let interim = "";
        for (let index = event.resultIndex; index < event.results.length; index += 1) {
          const text = event.results[index][0].transcript;
          if (event.results[index].isFinal) finalText += `${text} `;
          else interim += text;
        }
        target.value = `${startingText}${startingText ? " " : ""}${finalText}${interim}`.trim();
        target.dispatchEvent(new Event("input", { bubbles: true }));
      };
      recognition.onerror = (event) => {
        if (status) status.textContent = event.error === "not-allowed" ? "Microphone permission was denied. Type your idea instead." : `Voice input stopped: ${event.error}.`;
      };
      recognition.onend = () => {
        if (status && status.textContent.startsWith("Listening")) status.textContent = "Transcript ready. Review it before saving.";
        button.classList.remove("is-recording");
        button.setAttribute("aria-pressed", "false");
        if (stop) stop.classList.add("d-none");
        activeRecognition = null;
        activeButton = null;
      };
      recognition.start();
    });
  });

  document.querySelectorAll("[data-voice-stop]").forEach((button) => button.addEventListener("click", () => activeRecognition?.stop()));

  document.querySelectorAll("[data-count-for]").forEach((counter) => {
    const input = document.getElementById(counter.dataset.countFor);
    if (!input) return;
    const render = () => {
      const value = input.value || "";
      counter.textContent = counter.textContent.includes("word") ? `${value.trim() ? value.trim().split(/\s+/).length : 0} words` : `${value.length} characters`;
    };
    input.addEventListener("input", render);
    render();
  });

  document.querySelectorAll("[data-copy-target]").forEach((button) => {
    button.addEventListener("click", async () => {
      const input = document.getElementById(button.dataset.copyTarget);
      if (!input) return;
      try {
        await navigator.clipboard.writeText(input.value);
        const previous = button.textContent;
        button.textContent = "Copied";
        setTimeout(() => { button.textContent = previous; }, 1400);
      } catch (_) {
        input.select();
        document.execCommand("copy");
      }
    });
  });

  document.querySelectorAll("[data-clear-target]").forEach((button) => {
    button.addEventListener("click", () => {
      const input = document.getElementById(button.dataset.clearTarget);
      if (!input) return;
      input.value = "";
      input.dispatchEvent(new Event("input", { bubbles: true }));
      input.focus();
    });
  });

  document.querySelectorAll("[data-speak-target]").forEach((button) => {
    button.addEventListener("click", () => {
      const input = document.getElementById(button.dataset.speakTarget);
      if (!input || !window.speechSynthesis) {
        button.textContent = "Read aloud unavailable";
        return;
      }
      if (window.speechSynthesis.speaking) {
        window.speechSynthesis.cancel();
        button.textContent = "Read script";
        return;
      }
      const utterance = new SpeechSynthesisUtterance(input.value);
      utterance.lang = "en-IN";
      utterance.onend = () => { button.textContent = "Read script"; };
      button.textContent = "Stop reading";
      window.speechSynthesis.speak(utterance);
    });
  });
})();
