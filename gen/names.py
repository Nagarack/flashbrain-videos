import re
PROPER = ["Joconde", "Mona Lisa", "Apollo", "Zanzibar", "Napoléon", "Napoleon", "Oxford", "Sahara", "Australie", "Australia", "Canada", "Russie", "Russia",
          "Pluton", "Pluto", "France", "Alaska", "Antarctique", "Antarctica", "Baïkal", "Baikal", "Mars", "Saturne", "Saturn", "Lune", "Moon", "Terre", "Earth",
          "Soleil", "Sun", "Olympe", "Olympus", "Everest", "Mariannes", "Mariana", "Cléopâtre", "Cleopatra", "Vikings", "Romains", "Romans", "Eiffel", "ADN", "DNA",
          "SMS", "Merry Christmas", "Engelbart", "CERN", "ENIAC", "Apollo 11", "Niépce"]
def nice(t):
    """'LES FLAMANTS ROSES' -> 'Les flamants roses', keeping proper nouns capitalized."""
    t = t.lower(); t = t[:1].upper() + t[1:]
    for p in PROPER:
        t = re.sub(r"(?<![\w])" + re.escape(p.lower()) + r"(?![\w])", p, t, flags=re.I)
    return t
