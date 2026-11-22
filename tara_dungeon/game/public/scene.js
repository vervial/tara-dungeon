// Presentation uses public observations only. No outcomes or hidden rooms are inferred.
export function renderScene(state, previous) {
  const scene = document.getElementById("scene");
  const hazard = state.current_room.hazard;
  const variant =
    state.status !== "active"
      ? "ended"
      : state.combat
        ? "combat"
        : hazard && !hazard.resolved
          ? "hazard"
          : state.concealed
            ? "concealed"
            : "quiet";
  scene.dataset.variant = variant;
  scene.dataset.status = state.status;
  document.getElementById("sceneKind").textContent =
    state.status !== "active"
      ? "EXPEDITION " + state.status.replaceAll("_", " ").toUpperCase()
      : state.combat
        ? "AN ENCOUNTER"
        : state.concealed
          ? "UNDER COVER"
          : "THE DESCENT";
  const endings = {
    won: "The Warden has fallen",
    dead: "The last torch fades",
    exited: "The path ends here",
    budget_exhausted: "The dungeon outlasted you",
  };
  document.getElementById("sceneTitle").textContent =
    endings[state.status] ||
    (state.current_room.boss
      ? "The Warden’s chamber"
      : `Chamber ${state.position}`);
  document.getElementById("sceneNumber").textContent = state.position;
  document.getElementById("sceneDescription").textContent = state.combat
    ? "Enemies bar your way. Choose your next move."
    : hazard && !hazard.resolved
      ? "An obstacle blocks the passage. Assess your supplies."
      : state.status !== "active"
        ? "Your expedition is recorded. Begin again through Expedition settings."
        : "Beyond the torchlight, the dungeon waits.";
  const feedback = document.getElementById("feedback");
  if (previous && previous.character_file !== state.character_file)
    feedback.textContent = "";
  if (
    previous &&
    previous !== state &&
    previous.character_file === state.character_file
  ) {
    const delta = state.character.health - previous.character.health;
    const manaDelta = state.character.mana - previous.character.mana;
    const bagDelta = state.backpack.length - previous.backpack.length;
    const changes = [];
    if (delta) changes.push(`${delta > 0 ? "+" : ""}${delta} HP`);
    if (manaDelta) changes.push(`${manaDelta > 0 ? "+" : ""}${manaDelta} MP`);
    if (bagDelta)
      changes.push(`${bagDelta > 0 ? "+" : ""}${bagDelta} supplies`);
    if (changes.length) {
      feedback.textContent = changes.join(" · ");
      feedback.className = delta < 0 ? "damage" : "reward";
      if (!matchMedia("(prefers-reduced-motion: reduce)").matches)
        feedback.animate(
          [
            { opacity: 0, transform: "translateY(8px)" },
            { opacity: 1, transform: "translateY(0)" },
          ],
          { duration: 280 },
        );
    } else feedback.textContent = "";
    if (
      previous.position !== state.position &&
      !matchMedia("(prefers-reduced-motion: reduce)").matches
    )
      scene.animate([{ opacity: 0.35 }, { opacity: 1 }], { duration: 450 });
  }
}
