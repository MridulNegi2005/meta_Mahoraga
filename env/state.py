def build_state_dict(agent_hp, enemy_hp, resistances, last_enemy_attack_type,
                     last_enemy_subtype, last_action, turn_number,
                     attack_history=None, adaptation_stack=0, heal_cooldown=0,
                     last_adapted_category=None):
    return {
        "agent_hp": agent_hp,
        "enemy_hp": enemy_hp,
        "resistances": {
            "physical": resistances["PHYSICAL"],
            "ce": resistances["CE"],
            "technique": resistances["TECHNIQUE"]
        },
        "last_enemy_attack_type": last_enemy_attack_type,
        "last_enemy_subtype": last_enemy_subtype,
        "last_action": last_action,
        "turn_number": turn_number,
        "adaptation_stack": adaptation_stack,
        "heal_cooldown": heal_cooldown,
        "last_adapted_category": last_adapted_category,
        "attack_history": attack_history if attack_history else []
    }
