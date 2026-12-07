// Derive elapsed time from the clock: background tabs can delay interval callbacks.
class WorkoutRestTimer {
  constructor(element) {
    this.element = element;
    this.interval = null;
    this.startedAt = null;
  }
  start() {
    this.stop();
    this.startedAt = performance.now();
    this.element.hidden = false;
    this.render();
    this.interval = window.setInterval(() => this.render(), 250);
  }
  render() {
    const seconds = Math.floor((performance.now() - this.startedAt) / 1000);
    this.element.querySelector("[data-rest-time]").textContent =
      `${String(Math.floor(seconds / 60)).padStart(2, "0")}:${String(seconds % 60).padStart(2, "0")}`;
  }
  stop() {
    if (this.interval !== null) window.clearInterval(this.interval);
    this.interval = null;
    this.startedAt = null;
    this.element.hidden = true;
  }
}
