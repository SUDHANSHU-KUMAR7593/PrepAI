/**
 * PrepAI AI Tutor — interactive follow-ups and saving revision notes
 */
(function () {
  const root = document.getElementById("tutor-app");
  if (!root) return;

  const csrfToken = root.dataset.csrf || "";
  const $ = (id) => document.getElementById(id);

  function escapeHtml(value) {
    return String(value ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function showToast(message, type = "success") {
    const node = document.createElement("div");
    node.className = `flash ${type} runtime`;
    node.textContent = message;
    document.body.appendChild(node);
    setTimeout(() => {
      node.style.opacity = "0";
      setTimeout(() => node.remove(), 400);
    }, 4500);
  }

  function renderList(items, targetId, wrapId) {
    const target = $(targetId);
    const wrap = $(wrapId);
    if (!target || !wrap) return;
    if (!items || !items.length) {
      wrap.classList.add("hidden");
      target.innerHTML = "";
      return;
    }
    wrap.classList.remove("hidden");
    target.innerHTML = items.map((item) => `<li>${escapeHtml(item)}</li>`).join("");
  }

  function renderExamples(examples) {
    const target = $("tutor-examples");
    const wrap = $("tutor-examples-wrap");
    if (!target || !wrap) return;
    if (!examples || !examples.length) {
      wrap.classList.add("hidden");
      target.innerHTML = "";
      return;
    }
    wrap.classList.remove("hidden");
    target.innerHTML = examples
      .map((ex) => `<pre class="code-example">${escapeHtml(ex)}</pre>`)
      .join("");
  }

  function renderFollowUpSuggestions(items) {
    const wrap = $("tutor-suggestions");
    if (!wrap) return;
    if (!items || !items.length) {
      wrap.innerHTML = "";
      return;
    }
    wrap.innerHTML = items
      .map(
        (q) =>
          `<button type="button" class="chip-btn followup-chip" data-q="${escapeHtml(q)}">${escapeHtml(q)}</button>`
      )
      .join("");
  }

  function updateResult(result) {
    $("tutor-result-card")?.classList.remove("hidden");
    $("tutor-res-title").textContent = result.title || "";
    $("tutor-res-summary").textContent = result.summary || "";
    $("tutor-res-explanation").textContent = result.explanation || "";
    $("tutor-prev-context").value = `${result.title || ""}\n${result.summary || ""}\n${result.explanation || ""}`;
    renderExamples(result.examples || []);
    renderList(result.use_cases || [], "tutor-use-cases", "tutor-use-cases-wrap");
    renderList(result.revision_notes || [], "tutor-revision-notes", "tutor-revision-wrap");
    renderList(result.debugging_tips || [], "tutor-debug-tips", "tutor-debug-wrap");
    renderFollowUpSuggestions(result.follow_up_suggestions || []);
  }

  async function askFollowUp(questionText) {
    const topic = $("tutor-topic")?.value.trim();
    if (!topic || !questionText) return;
    const btn = $("tutor-followup-btn");
    if (btn) {
      btn.disabled = true;
      btn.textContent = "Thinking...";
    }
    try {
      const resp = await fetch("/api/tutor/ask", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-CSRFToken": csrfToken,
        },
        body: JSON.stringify({
          topic,
          level: $("tutor-level")?.value || "beginner",
          mode: "followup",
          hinglish: Boolean($("tutor-hinglish")?.checked),
          followUp: questionText,
          previousContext: $("tutor-prev-context")?.value || "",
        }),
      });
      const data = await resp.json().catch(() => ({}));
      if (!resp.ok) throw new Error(data.error || "Follow-up request failed");
      updateResult(data.result);
      if ($("tutor-followup-input")) $("tutor-followup-input").value = "";
    } catch (err) {
      showToast(err.message, "error");
    } finally {
      if (btn) {
        btn.disabled = false;
        btn.textContent = "Ask follow-up";
      }
    }
  }

  $("tutor-form")?.addEventListener("submit", () => {
    const btn = $("tutor-submit-btn");
    if (btn) {
      btn.disabled = true;
      btn.textContent = "Generating...";
    }
  });

  $("tutor-followup-form")?.addEventListener("submit", (e) => {
    e.preventDefault();
    const q = $("tutor-followup-input")?.value.trim();
    if (q) askFollowUp(q);
  });

  $("tutor-suggestions")?.addEventListener("click", (e) => {
    const chip = e.target.closest(".followup-chip");
    if (chip?.dataset.q) {
      askFollowUp(chip.dataset.q);
    }
  });

  $("save-tutor-note")?.addEventListener("click", async () => {
    const btn = $("save-tutor-note");
    const title = $("tutor-res-title")?.textContent.trim();
    const summary = $("tutor-res-summary")?.textContent.trim();
    const explanation = $("tutor-res-explanation")?.textContent.trim();
    const notes = Array.from(document.querySelectorAll("#tutor-revision-notes li"))
      .map((li) => `- ${li.textContent}`)
      .join("\n");
    const content = [summary, explanation, notes ? `Key Revision Points:\n${notes}` : ""]
      .filter(Boolean)
      .join("\n\n");

    if (!title || !content) return;
    btn.disabled = true;
    try {
      const resp = await fetch("/api/tutor/save-note", {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-CSRFToken": csrfToken },
        body: JSON.stringify({
          title,
          topic: $("tutor-topic")?.value.trim() || title,
          content,
          hinglish: Boolean($("tutor-hinglish")?.checked),
          sourceType: "tutor",
        }),
      });
      const data = await resp.json().catch(() => ({}));
      if (!resp.ok) throw new Error(data.error || "Could not save note");
      btn.textContent = "Saved to My Learning ✓";
      showToast("Saved explanation to My Learning.");
    } catch (err) {
      btn.disabled = false;
      showToast(err.message, "error");
    }
  });
})();

