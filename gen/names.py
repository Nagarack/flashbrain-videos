import re
PROPER = ["Joconde", "Mona Lisa", "Apollo", "Zanzibar", "Napoléon", "Napoleon", "Oxford", "Sahara", "Australie", "Australia", "Canada", "Russie", "Russia",
          "Pluton", "Pluto", "France", "Alaska", "Antarctique", "Antarctica", "Baïkal", "Baikal", "Mars", "Saturne", "Saturn", "Lune", "Moon", "Terre", "Earth",
          "Soleil", "Sun", "Olympe", "Olympus", "Everest", "Mariannes", "Mariana", "Cléopâtre", "Cleopatra", "Vikings", "Romains", "Romans", "Eiffel", "ADN", "DNA",
          "Diatlov", "Dyatlov", "Mary Celeste", "Wow!", "Voynich", "Yale", "Dan Cooper", "Roanoke", "John White", "Croatoan", "Hessdalen", "Tamam Shud", "Groenland", "Greenland", "Neptune", "Uranus", "Paris", "Brésil", "Brazil", "Pripyat", "Tchernobyl", "Chernobyl", "North Sentinel", "Natron", "Turkménistan", "Turkmenistan", "Centralia", "Mexique", "Mexico", "Guinée", "Guinea", "George Washington", "Europe", "Cameroun", "Cameroon", "Pérou", "Peru", "Yellowstone", "Strasbourg", "Death Valley", "Gympie", "Ohio", "Sagittaire", "Sagittarius", "Écosse", "Scotland", "Norvège", "Norway", "Chicago", "Japon", "Japan", "Ural", "Oural", "Atlantique", "Atlantic", "America", "Amérique", "Spain", "Espagne", "England", "Angleterre", "Jerry Ehman", "FBI",
          "SMS", "Merry Christmas", "Engelbart", "CERN", "ENIAC", "Apollo 11", "Niépce"]
def nice(t):
    """'LES FLAMANTS ROSES' -> 'Les flamants roses', keeping proper nouns capitalized."""
    t = t.lower(); t = t[:1].upper() + t[1:]
    for p in PROPER:
        t = re.sub(r"(?<![\w])" + re.escape(p.lower()) + r"(?![\w])", p, t, flags=re.I)
    return t
