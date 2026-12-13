// Leitura generica da ficha: o sistema de RPG e livre, entao a forma dos dados decide o desenho.

const LABELS: Record<string, string> = {
  name: "Nome", race: "Raça", class: "Classe", subclass: "Subclasse", level: "Nível",
  background: "Antecedente", alignment: "Tendência", age: "Idade", height: "Altura", weight: "Peso",
  experience: "Experiência", xp: "Experiência", attributes: "Atributos", abilities: "Habilidades",
  stats: "Atributos", strength: "Força", dexterity: "Destreza", constitution: "Constituição",
  intelligence: "Inteligência", wisdom: "Sabedoria", charisma: "Carisma", combat: "Combate",
  hit_points: "Pontos de vida", hp: "Pontos de vida", armor_class: "Classe de armadura",
  proficiency_bonus: "Bônus de proficiência", speed: "Deslocamento", initiative: "Iniciativa",
  skills: "Perícias", saving_throws: "Testes de resistência", features: "Características",
  languages: "Idiomas", spells: "Magias", equipment: "Equipamento", inventory: "Inventário",
  party: "Grupo", notes: "Anotações", description: "Descrição",
};

/** Chave do YAML sem acentos e em minusculas, para comparar. */
export const fold = (key: string) =>
  key.normalize("NFD").replace(/\p{Diacritic}/gu, "").toLowerCase().replace(/[\s-]+/g, "_");

/** Rotulo em portugues; chaves desconhecidas so perdem o "_" e ganham maiuscula. */
export function label(key: string): string {
  const known = LABELS[fold(key)];
  if (known) return known;
  const words = key.replaceAll("_", " ");
  return words.charAt(0).toUpperCase() + words.slice(1);
}

export const isScalar = (value: unknown) => value === null || typeof value !== "object";

export function text(value: unknown): string {
  if (value === null || value === undefined || value === "") return "—";
  if (typeof value === "boolean") return value ? "sim" : "não";
  return String(value);
}

/** So muda o destaque visual; o valor mostrado e sempre o da ficha. */
export function vital(key: string): "life" | "defense" | null {
  const k = fold(key);
  if (/(^|_)(pv|hp|vida|hit_points|health|vitalidade)(_|$)/.test(k)) return "life";
  if (/(^|_)(ca|ac|armadura|defesa|armor|armour|defense)(_|$)/.test(k)) return "defense";
  return null;
}

type Entry = [string, unknown];

/** Um grupo de numeros (atributos, combate) vira caixas; textos longos, nao. */
function isStatGroup(value: unknown): value is Record<string, unknown> {
  if (!value || typeof value !== "object" || Array.isArray(value)) return false;
  const values = Object.values(value);
  return (
    values.length > 0 &&
    values.some((v) => typeof v === "number") &&
    values.every((v) => typeof v === "number" || (typeof v === "string" && v.length <= 10))
  );
}

export function splitSheet(sheet: Record<string, unknown>) {
  const identity: Entry[] = [];
  const stats: [string, Record<string, unknown>][] = [];
  const sections: Entry[] = [];
  for (const [key, value] of Object.entries(sheet)) {
    if (fold(key) === "name" || fold(key) === "nome") continue; // ja e o titulo
    if (isScalar(value) && text(value).length <= 40) identity.push([key, value]);
    else if (isStatGroup(value)) stats.push([key, value]);
    else sections.push([key, value]);
  }
  return { identity, stats, sections };
}
