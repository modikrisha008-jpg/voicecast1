(() => {
  const SpeechRecognition =
    window.SpeechRecognition || window.webkitSpeechRecognition;

  let activeRecognition = null;
  let activeButton = null;

  document.querySelectorAll("[data-voice-start]").forEach((button) => {
    button.addEventListener("click", () => {
      const target = document.getElementById(button.dataset.voiceStart);
      const status = document.querySelector("[data-voice-status]");
      const stop = document.querySelector("[data-voice-stop]");

      if (!target) return;

      if (!SpeechRecognition) {
        if (status) {
          status.textContent =
            "Voice input is not supported here. You can type your idea instead.";
        }
        return;
      }

      if (activeRecognition) {
        activeRecognition.stop();
        return;
      }

      const recognition = new SpeechRecognition();
      const languageSelect = document.getElementById("id_language");
      const selectedLanguage = languageSelect?.value || "Hinglish";

      if (selectedLanguage === "Hindi") {
        recognition.lang = "hi-IN";
      } else {
        recognition.lang = "en-IN";
      }

      recognition.continuous = true;
      recognition.interimResults = true;

      const startingText = target.value.trim();
      let finalText = "";
      let hadError = false;

      activeRecognition = recognition;
      activeButton = button;

      button.classList.add("is-recording");
      button.setAttribute("aria-pressed", "true");

      if (stop) stop.classList.remove("d-none");

      recognition.onstart = () => {
        if (status) status.textContent = "Listening… Speak your idea.";
      };

      recognition.onresult = (event) => {
        let interim = "";

        for (
          let index = event.resultIndex;
          index < event.results.length;
          index += 1
        ) {
          const spokenText = event.results[index][0].transcript;

          if (event.results[index].isFinal) {
            finalText += `${spokenText} `;
          } else {
            interim += spokenText;
          }
        }

        target.value =
          `${startingText}${startingText ? " " : ""}${finalText}${interim}`.trim();

        target.dispatchEvent(new Event("input", { bubbles: true }));
      };

      recognition.onerror = (event) => {
        hadError = true;

        if (status) {
          status.textContent =
            `Voice input error: ${event.error}. You can type instead.`;
        }
      };

      recognition.onend = () => {
        if (status && !hadError) {
          status.textContent =
            "Voice captured. Review the transcript before continuing.";
        }

        button.classList.remove("is-recording");
        button.setAttribute("aria-pressed", "false");

        if (stop) stop.classList.add("d-none");

        activeRecognition = null;
        activeButton = null;
      };

      recognition.start();
    });
  });

  document.querySelectorAll("[data-voice-stop]").forEach((button) => {
    button.addEventListener("click", () => {
      activeRecognition?.stop();
    });
  });

  document.querySelectorAll("[data-count-for]").forEach((counter) => {
    const input = document.getElementById(counter.dataset.countFor);

    if (!input) return;

    const render = () => {
      const value = input.value || "";

      counter.textContent = counter.textContent.includes("word")
        ? `${value.trim() ? value.trim().split(/\s+/).length : 0} words`
        : `${value.length} characters`;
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

        const previousText = button.textContent;
        button.textContent = "Copied";

        setTimeout(() => {
          button.textContent = previousText;
        }, 1400);
      } catch {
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
      utterance.onend = () => {
        button.textContent = "Read script";
      };

      button.textContent = "Stop reading";
      window.speechSynthesis.speak(utterance);
    });
  });
})();