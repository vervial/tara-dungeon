import { el } from "/ui/dom.js";
const $ = (id) => document.getElementById(id);
export function renderPlayer(s) {
  const compact = document.getElementById("quickHud");
  compact.replaceChildren();
  for (const text of [
    `♥ ${s.character.health}/${s.max_health} HP`,
    `◇ ${s.character.mana}/${s.max_mana} MP`,
    `Bag ${s.backpack.length}/${s.backpack_capacity}`,
  ])
    compact.append(el("span", text));
  const bagLink = compact.lastElementChild;
  const link = el("a", bagLink.textContent);
  link.href = "#bagTitle";
  bagLink.replaceWith(link);
  $("characterTitle").textContent = s.archetype;
  $("character").replaceChildren();
  for (const [name, value, max, cls] of [
    ["Health", s.character.health, s.max_health, "fill"],
    ["Mana", s.character.mana, s.max_mana, "fill mana"],
  ]) {
    const row = el("div", `${name} ${value} / ${max}`);
    const meter = el("div", undefined, "meter"),
      fill = el("div", undefined, cls);
    fill.style.width = (100 * value) / max + "%";
    meter.setAttribute("role", "meter");
    meter.setAttribute("aria-label", name);
    meter.setAttribute("aria-valuenow", value);
    meter.setAttribute("aria-valuemin", 0);
    meter.setAttribute("aria-valuemax", max);
    meter.append(fill);
    $("character").append(row, meter);
  }
  for (const [name, value] of Object.entries(s.effective)) {
    const row = el("div", undefined, "stat");
    row.append(
      el("span", name[0].toUpperCase() + name.slice(1)),
      el("strong", String(value)),
    );
    $("character").append(row);
  }
  $("character").append(
    el("p", `Armor ${s.armor} · Initiative ${s.initiative}`, "hint"),
  );
  for (const b of s.buffs)
    $("character").append(
      el(
        "p",
        `${b.attribute} ${b.amount >= 0 ? "+" : ""}${b.amount} · ${b.remaining} rounds`,
        "hint",
      ),
    );
}
