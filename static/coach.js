// "Beat last time": shows the previous result and a target beside each set,
// and celebrates a personal record. The data is embedded in the page, so it works offline.
(() => {
  const node = document.querySelector("#coach-data");
  const editor = document.querySelector("#workout-editor");
  if (!node || !editor) return;
  let data;
  try {
    data = JSON.parse(node.textContent);
  } catch {
    return;
  }

  // Mirrors exercise_key in coach.py.
  const keyFor = (name, unit) => `${unit}:${name.trim().replace(/\s+/g, " ").toLowerCase()}`;
  const shortDate = (iso) => new Date(`${iso}T00:00:00Z`).toLocaleDateString(undefined, {
    month: "short", day: "numeric", timeZone: "UTC",
  });
  const describe = ([result, weight], unit) =>
    `${result} ${unit === "minutes" ? "min" : "reps"}${weight ? ` × ${weight} lb` : ""}`;

  // Scores compare weight first and then reps, or just reps or minutes without weight.
  const beats = (score, other) => score[0] > other[0] || (score[0] === other[0] && score[1] > other[1]);

  function read(row, unit) {
    const result = Number(row.querySelector("[data-set-result]").value);
    const weight = unit === "reps" ? Number(row.querySelector("[data-set-weight]").value) : 0;
    if (!(result > 0) || !(weight >= 0)) return null;
    return weight > 0 ? { kind: "weighted", score: [weight, result] } : { kind: "unweighted", score: [result, 0] };
  }

  function line(container, name, text) {
    let element = container.querySelector(`.${name}`);
    if (!element) {
      element = document.createElement("p");
      element.className = name;
      if (name === "coach-record") element.setAttribute("aria-live", "polite");
      container.append(element);
    }
    if (element.textContent !== text) element.textContent = text;
    element.hidden = !text;
  }

  function render() {
    // The best set entered so far in this workout, per exercise and kind.
    const today = new Map();
    editor.querySelectorAll("[data-workout-exercise]").forEach((exercise) => {
      const unit = exercise.querySelector("[data-set-unit]")?.value ?? exercise.dataset.unit;
      const name = exercise.querySelector("[data-exercise-name]")?.value ??
        exercise.querySelector("[data-exercise-title]").textContent;
      const key = keyFor(name, unit);
      const past = Object.hasOwn(data.history, key) ? data.history[key] : null;
      const planned = data.targets[exercise.dataset.workoutExercise];
      const targets = planned?.exercise === key ? planned.sets : [];

      exercise.querySelectorAll("[data-workout-set]").forEach((row, index) => {
        let box = row.querySelector(".set-coach");
        if (!past) {
          box?.remove();
          return;
        }
        if (!box) {
          box = document.createElement("div");
          box.className = "set-coach";
          row.append(box);
        }
        const previous = past.sets[Math.min(index, past.sets.length - 1)];
        line(box, "coach-last", `Last time (${shortDate(past.date)}): ${describe(previous, unit)}`);
        const target = targets[Math.min(index, targets.length - 1)];
        line(box, "coach-target", target ? `Today's target: ${describe(target, unit)}` : "");

        const entered = read(row, unit);
        let record = false;
        if (entered) {
          const best = past[entered.kind]?.map(Number);
          const slot = `${key}|${entered.kind}`;
          const earlier = today.get(slot);
          record = Boolean(best) && beats(entered.score, [best[0], best[1] ?? 0]) &&
            (!earlier || beats(entered.score, earlier));
          if (!earlier || beats(entered.score, earlier)) today.set(slot, entered.score);
        }
        line(box, "coach-record", record ? "🏆 New personal record!" : "");
      });
    });
  }

  editor.addEventListener("input", render);
  editor.addEventListener("change", render);
  // Buttons add, remove or restore sets. Update after their own handlers finish.
  document.addEventListener("click", () => window.setTimeout(render, 0));
  render();
})();
