import { el, sprite } from "/ui/dom.js";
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
  document.body.dataset.combat = String(state.combat);
  scene.dataset.status = state.status;
  document.getElementById("sceneKind").textContent =
    state.status !== "active"
      ? "EXPEDITION " + state.status.replaceAll("_", " ").toUpperCase()
      : state.combat
        ? "AN ENCOUNTER"
        : state.concealed
          ? "UNDER COVER"
          : "INSIDE THE DUNGEON";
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
      : state.position === "A1"
        ? "The dungeon entrance"
        : `Room ${state.position}`);
  document.getElementById("sceneNumber").textContent = state.position;
  document.getElementById("sceneDescription").textContent = state.combat
    ? "Enemies bar your way. Choose your next move."
    : hazard && !hazard.resolved
      ? "An obstacle blocks the passage. Assess your supplies."
      : state.status !== "active"
        ? "Your expedition is recorded. Begin again through Expedition settings."
        : "Find and defeat the Warden.";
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

let lastCombat;
export function renderNavigation(state, { busy, onMove, onDoor }) {
  const grid = document.getElementById("grid");
  const disclosure = document.getElementById("mapDisclosure");
  const mobile = matchMedia("(max-width:700px)").matches;
  if (!state.combat || !mobile) disclosure.open = true;
  else if (lastCombat !== state.combat) disclosure.open = false;
  disclosure.closest(".navigation-map").dataset.combat = String(state.combat);
  lastCombat = state.combat;
  document.getElementById("mapHelp").textContent =
    state.status !== "active"
      ? "Your journey has ended."
      : state.combat
        ? "Fight the monster or retreat before moving."
        : state.current_room.hazard && !state.current_room.hazard.resolved
          ? "An obstacle blocks the way. Clear it below, or retreat."
          : "Find the Warden. Click a lit room to move.";
  grid.replaceChildren();
  const known = new Set(Object.keys(state.map));
  for (const room of Object.values(state.map))
    for (const exit of Object.values(room.exits)) known.add(exit.room);
  const exits = Object.entries(state.current_room.exits);
  const arrows = { north: "↑", east: "→", south: "↓", west: "←" };
  const blocked =
    state.current_room.hazard && !state.current_room.hazard.resolved;
  for (let y = 1; y <= 5; y++)
    for (let x = 0; x < 5; x++) {
      const id = String.fromCharCode(65 + x) + y;
      const route = exits.find(([, exit]) => exit.room === id);
      const current = id === state.position;
      const cell = el(route ? "button" : "div", undefined, "map-room");
      cell.dataset.room = id;
      if (current) {
        cell.classList.add("you");
        cell.setAttribute("aria-current", "location");
        const heroes = {
          Warrior: 96,
          Thief: 111,
          Mage: 84,
          Ranger: 112,
          Battlemage: 87,
          Guardian: 97,
          Acrobat: 99,
        };
        cell.append(
          sprite(heroes[state.archetype] ?? 96, "hero-art"),
          el("span", "YOU"),
          el("small", id),
        );
      } else if (route) {
        const [direction, exit] = route;
        cell.classList.add(exit.locked ? "locked" : "reachable");
        cell.append(
          el("strong", exit.locked ? "⚿" : arrows[direction]),
          el("span", exit.locked ? "Locked" : "Go"),
          el("small", id),
        );
        cell.setAttribute(
          "aria-label",
          exit.locked ? `Locked door ${direction}` : `Go ${direction}`,
        );
        cell.disabled =
          busy || state.status !== "active" || state.combat || Boolean(blocked);
        cell.title = state.combat
          ? "Fight or retreat first"
          : blocked
            ? "Resolve the obstacle first"
            : exit.locked
              ? "Choose how to unlock this door below"
              : `Enter room ${id}${exit.visited ? "" : " · unexplored"}`;
        if (exit.locked) cell.onclick = () => onDoor(direction);
        else {
          const action = { action: "move", direction };
          cell.dataset.action = JSON.stringify(action);
          cell.onclick = () => onMove(action);
        }
      } else {
        cell.classList.add(state.map[id] ? "visited" : "unexplored");
        cell.append(el("span", known.has(id) ? id : "?"));
        cell.setAttribute(
          "aria-label",
          known.has(id)
            ? `Room ${id}, not an adjoining doorway`
            : "Unexplored room",
        );
      }
      // Draw only doorways already present in the public discovered map.
      for (const [direction, exit] of Object.entries(
        state.map[id]?.exits || {},
      )) {
        const doorway = el(
          "i",
          undefined,
          `doorway doorway-${direction}${exit.locked ? " door-locked" : ""}`,
        );
        doorway.setAttribute("aria-hidden", "true");
        cell.append(doorway);
      }
      grid.append(cell);
    }
}
