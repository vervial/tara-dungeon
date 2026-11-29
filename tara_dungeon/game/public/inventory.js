import { sprite, pixelIcon } from "/ui/dom.js";

export function itemDetail(i) {
  if (i.kind === "weapon")
    return `${i.hands} hand${i.hands > 1 ? "s" : ""} · damage +${i.damage} · initiative ${i.initiative >= 0 ? "+" : ""}${i.initiative}${i.ranged ? " · Dexterity" : ""}`;
  if (i.kind === "shield" || i.kind === "armor")
    return `Armor +${i.armor} · initiative ${i.initiative}`;
  if (i.kind === "potion")
    return i.effect
      ? `${i.effect} ${i.magnitude > 0 ? "+" : ""}${i.magnitude}${i.duration ? " · " + i.duration + " combat rounds" : ""}`
      : "Effect unknown · identify or drink";
  return i.kind;
}

export function itemArt(i) {
  if (["key", "scroll", "rope", "lockpick", "armor"].includes(i.kind))
    return pixelIcon(i.kind, "item-art");
  if (i.kind === "weapon" && i.ranged)
    return pixelIcon("bow", "item-art");
  const name = i.name.toLowerCase();
  const tile =
    i.kind === "potion"
      ? name.includes("green")
        ? 114
        : name.includes("violet")
          ? 116
          : name.includes("amber")
            ? 115
            : 113
      : i.kind === "shield"
        ? 102
        : i.kind === "weapon"
          ? name.includes("axe")
            ? 118
            : name.includes("mace") || name.includes("hammer")
              ? 117
              : 104
          : 89;
  const art = sprite(tile, "item-art");
  if (i.kind === "potion" && name.includes("violet"))
    art.classList.add("potion-violet");
  if (i.kind === "potion" && name.includes("amber"))
    art.classList.add("potion-amber");
  return art;
}

export function createInventory({ el, button, getState, readonly = false }) {
  function itemCard(i, container, location) {
    const state = getState ? getState() : null;
    const card = el("div", undefined, "item illustrated-item");
    card.append(itemArt(i));
    card.append(el("strong", i.name), el("small", itemDetail(i)));
    if (!readonly && button && state) {
      const actions = el("div", undefined, "actions");
      if (location === "loot")
        actions.append(
          button(
            "Take",
            { action: "pickup", item: i.id },
            state.backpack.length >= state.backpack_capacity ||
              !state.current_room.loot_available,
          ),
        );
      else {
        actions.append(button("Drop", { action: "drop", item: i.id }));
        if (location === "bag") {
          if (["weapon", "shield", "armor"].includes(i.kind)) {
            actions.append(
              button("Equip", { action: "equip", item: i.id, slot: 0 }),
            );
            if (i.hands === 1)
              actions.append(
                button("Equip other hand", {
                  action: "equip",
                  item: i.id,
                  slot: 1,
                }),
              );
          }
          if (i.kind === "potion") {
            actions.append(button("Drink", { action: "drink", item: i.id }));
            if (!i.effect)
              actions.append(
                button(
                  "Identify",
                  { action: "identify", item: i.id },
                  !state.backpack.some((x) => x.kind === "scroll"),
                ),
              );
          }
        }
      }
      card.append(actions);
    }
    container.append(card);
  }

  return { itemCard };
}
