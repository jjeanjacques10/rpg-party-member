import json

import yaml

from party_member import dice, rules
from party_member.importer import draft_to_files


def pairs(**values):
    return [{"field": k, "value": v} for k, v in values.items()]


# Do jeito que um modelo costuma devolver uma ficha escrita em Word.
ANSWER = {
    "name": "Mira",
    "wake_words": ["Mira"],
    "rules_system": "Dungeons & Dragons 5e",
    "identity": pairs(**{"Nível": "6"}),
    "attributes": pairs(
        **{"Força": "10 (+0)", "Destreza": "16 (+3)", "Sabedoria": "14 (+2)",
           "Percepção": "+8", "Sobrevivência": "+5"}
    ),
    "combat": pairs(**{"Pontos de Vida (PV)": "45 (6d8 + 12)"}),
    "inventory": [],
    "abilities": [],
    "relationships": pairs(Doran="Não confia nele"),
    "other": [],
    "personality": '"**Traço:** observa.\\n\\n**Ideal:** ninguém fica para trás."',
    "background": "",
    "memories": [],
    "proficiency_bonus": "+3",
    "save_proficiencies": ["Destreza"],
    "skill_proficiencies": [],
    "attacks": [{"name": "Besta leve", "ability": "força", "damage": "1d8 perfurante"}],
    "gm_notes": ["O pai dela era o capitão."],
    "missing": [],
}  # fmt: skip


def test_numbers_written_as_text_are_understood():
    _, files, _ = draft_to_files(json.dumps(ANSWER))
    sheet = yaml.safe_load(files["character.yaml"])
    who = rules.profile(sheet, sheet["dnd5e"])
    assert (who.max_hp, who.level, who.proficiency) == (45, 6, 3)

    options = dice.build_options(sheet, sheet["dnd5e"])
    assert options["percepcao"].modifier == 8 and options["sobrevivencia"].modifier == 5
    assert options["ataque com besta leve"].modifier == 6
    damage = options["dano de besta leve"]
    assert (damage.damage, damage.modifier) == ("1d8", 3)
    assert 4 <= dice.roll(damage).total <= 11

    assert "party" not in sheet and sheet["relacoes"] == {"Doran": "Não confia nele"}
    assert files["personality.md"].splitlines()[0] == "**Traço:** observa."
    (secret,) = yaml.safe_load(files["memories/inicio.yaml"])
    assert secret["knowledge"] == "unknown" and "capitão" in secret["content"]
