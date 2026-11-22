// Only format values explicitly supplied in public engine events.
export function eventTitle(event) {
  switch (event.type) {
    case "entered":
      return `Entered chamber ${event.room}`;
    case "player_attack":
      return `${event.weapon}: ${event.damage} damage`;
    case "spell_damage":
      return `Spell hit: ${event.damage} damage`;
    case "health_loss":
      return `${event.amount} HP lost · ${event.source}`;
    case "enemy_attack":
      return `Enemy attack: ${event.damage} damage`;
    case "cast":
      return `Cast ${event.spell} · ${event.cost} MP`;
    case "defend":
      return "You take a defensive stance";
    case "dodged":
      return `${event.defender === "player" ? "You" : "Enemy"} dodged`;
    case "door_attempt":
      return `Door ${event.method}: ${event.success ? "succeeded" : "failed"}`;
    case "skill_check":
      return `${event.attribute} check: ${event.success ? "succeeded" : "failed"}`;
    case "action":
      return `You chose ${String(event.request?.action || "an invalid action").replaceAll("_", " ")}`;
    default:
      return event.message || event.reason || event.type.replaceAll("_", " ");
  }
}
