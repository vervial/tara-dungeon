export function createInventory({ el, button, getState }) {
  function itemDetail(i) {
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
  function itemCard(i, container, location) {
    const state = getState();
    const card = el("div", undefined, "item");
    card.append(el("strong", i.name), el("small", itemDetail(i)));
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
    container.append(card);
  }

  return { itemCard };
}
