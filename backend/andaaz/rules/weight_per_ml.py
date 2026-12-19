"""Weight per ml of each food: a property of the food, never a guess about her kitchen.

SOURCE: USDA National Nutrient Database, SR Legacy (April 2018), household measures,
public domain. File food_portion.csv in
https://fdc.nal.usda.gov/fdc-datasets/FoodData_Central_sr_legacy_food_csv_2018-04.zip
Each entry lists the grams USDA gives for 1 cup, tablespoon or teaspoon, with its NDB
number. Water is 1 g per ml by definition.

ESTIMATES, NEVER EXACT: every weight is used as a range. The bands below are our own
ASSUMPTIONS (to be checked with a scale in S18): powders pack and loosen, grains and
soft foods vary a little, liquids hardly.

A food matches by its exact name only: "chawal ka aata" is never "chawal". A food that
is not listed gets no grams. Left out for want of a good source: gud, garam masala,
dhaniya powder, jeera powder, poha, rai, cut vegetables. Weakest entries: besan (looks
light) and dals (USDA weighed whole ones).
"""

from dataclasses import dataclass
from fractions import Fraction

from andaaz.rules.number_words import KA
from andaaz.rules.sensitive_words import phrases

# US customary measures, in ml. USDA's grams are per these.
CUP = Fraction("236.588")
TBSP = CUP / 16
TSP = CUP / 48

POWDER, GRAIN, SOFT, LIQUID = "powder", "grain", "soft", "liquid"
# ASSUMPTION: how far a real spoon or katori of it may differ from USDA's
BANDS = {POWDER: Fraction(15, 100), GRAIN: Fraction(5, 100), SOFT: Fraction(5, 100),
         LIQUID: Fraction(2, 100)}


@dataclass(frozen=True)
class Food:
    key: str
    kind: str  # powder, grain, soft or liquid
    names: tuple[frozenset[str], ...]
    usda: tuple[tuple[str, Fraction], ...]  # (grams, measure)
    source: str

    @property
    def low(self) -> Fraction:
        """Grams per ml, the band included."""
        return min(Fraction(grams) / ml for grams, ml in self.usda) * (1 - BANDS[self.kind])

    @property
    def high(self) -> Fraction:
        return max(Fraction(grams) / ml for grams, ml in self.usda) * (1 + BANDS[self.kind])


def _food(key: str, kind: str, names: str, usda: list, source: str) -> Food:
    return Food(key, kind, tuple(plain_name(name) for name in phrases(names)), tuple(usda),
                source)


def plain_name(name: frozenset[str]) -> frozenset[str]:
    """Without "ka, ke, ki": "chawal ka aata" and "chawal aata" are one name."""
    return name - KA


FOODS = (
    _food("rice", GRAIN, "चावल, chawal, rice", [("185", CUP), ("200", CUP)],
          "NDB 20044, 20050, 20452: rice, white, raw"),
    _food("dal", GRAIN,
          "दाल, मूंग दाल, मसूर दाल, अरहर दाल, तूर दाल, उड़द दाल, चना दाल, dal, moong dal, "
          "masoor dal, arhar dal, toor dal, urad dal, chana dal",
          [("192", CUP), ("207", CUP)], "NDB 16069, 16080, 16083, 16101, 16056: whole, raw"),
    _food("rajma", GRAIN, "राजमा, rajma", [("184", CUP)], "NDB 16032: kidney beans, raw"),
    _food("chickpeas", GRAIN, "छोले, काबुली चना, काबुली चने, chhole, chole, kabuli chana",
          [("200", CUP)], "NDB 16056: chickpeas, raw"),
    _food("semolina", GRAIN, "सूजी, रवा, sooji, rava", [("167", CUP)], "NDB 20066: semolina"),
    _food("sago", GRAIN, "साबूदाना, sabudana", [("152", CUP)], "NDB 20068: tapioca, pearl"),
    _food("sugar", GRAIN, "चीनी, cheeni, sugar", [("200", CUP), ("4.2", TSP)],
          "NDB 19335: sugars, granulated"),
    _food("salt", GRAIN, "नमक, namak, salt", [("292", CUP), ("6", TSP)], "NDB 2047: salt, table"),
    _food("wheat_flour", POWDER, "आटा, गेहूं आटा, aata, atta, gehu aata", [("120", CUP)],
          "NDB 20080: wheat flour, whole-grain"),
    _food("maida", POWDER, "मैदा, maida", [("125", CUP), ("137", CUP)],
          "NDB 20081, 20083: wheat flour, white"),
    _food("besan", POWDER, "बेसन, besan", [("92", CUP)], "NDB 16157: chickpea flour (besan)"),
    _food("rice_flour", POWDER, "चावल आटा, chawal aata, chawal atta, rice flour",
          [("158", CUP)], "NDB 20061: rice flour, white"),
    _food("cornflour", POWDER, "कॉर्नफ्लोर, कॉर्न फ्लोर, cornflour, corn flour, cornstarch",
          [("128", CUP)], "NDB 20027: cornstarch"),
    _food("cocoa", POWDER, "कोको पाउडर, कोको, cocoa powder, cocoa",
          [("86", CUP), ("5.4", TBSP)], "NDB 19165: cocoa, dry powder"),
    _food("turmeric", POWDER, "हल्दी, हल्दी पाउडर, haldi, haldi powder",
          [("3", TSP), ("9.4", TBSP)], "NDB 2043: turmeric, ground"),
    _food("chilli_powder", POWDER,
          "मिर्च पाउडर, लाल मिर्च पाउडर, mirch powder, laal mirch powder, red chilli powder",
          [("1.8", TSP), ("2.3", TSP)], "NDB 2031 cayenne, 2028 paprika"),
    _food("pepper", POWDER, "काली मिर्च पाउडर, kali mirch powder", [("2.3", TSP), ("6.9", TBSP)],
          "NDB 2030: pepper, black, ground"),
    _food("cardamom", POWDER, "इलायची पाउडर, elaichi powder", [("2", TSP), ("5.8", TBSP)],
          "NDB 2006: cardamom, ground"),
    _food("cinnamon", POWDER, "दालचीनी पाउडर, dalchini powder", [("2.6", TSP), ("7.8", TBSP)],
          "NDB 2010: cinnamon, ground"),
    _food("dry_ginger", POWDER, "सोंठ, सोंठ पाउडर, sonth, sonth powder",
          [("1.8", TSP), ("5.2", TBSP)], "NDB 2021: ginger, ground"),
    _food("baking_soda", POWDER,
          "बेकिंग सोडा, मीठा सोडा, खाने सोडा, baking soda, meetha soda, khane soda",
          [("4.6", TSP)], "NDB 18372: baking soda"),
    _food("baking_powder", POWDER, "बेकिंग पाउडर, baking powder", [("4.6", TSP), ("5", TSP)],
          "NDB 18369, 18371: baking powder"),
    _food("yeast", POWDER, "यीस्ट, yeast", [("4", TSP), ("12", TBSP)],
          "NDB 18375: yeast, active dry"),
    _food("cumin", GRAIN, "जीरा, jeera", [("2.1", TSP), ("6", TBSP)], "NDB 2014: cumin seed, whole"),
    _food("fennel", GRAIN, "सौंफ, saunf", [("2", TSP), ("5.8", TBSP)], "NDB 2018: fennel seed"),
    _food("fenugreek", GRAIN, "मेथी दाना, मेथीदाना, methi dana", [("3.7", TSP), ("11.1", TBSP)],
          "NDB 2019: fenugreek seed"),
    _food("sesame", GRAIN, "तिल, til", [("144", CUP), ("9", TBSP)], "NDB 12023: sesame seeds"),
    _food("peanuts", GRAIN, "मूंगफली, moongphali, peanuts", [("146", CUP)], "NDB 16087: peanuts, raw"),
    _food("almonds", GRAIN, "बादाम, badam", [("143", CUP)], "NDB 12061: almonds, whole"),
    _food("raisins", GRAIN, "किशमिश, kishmish", [("145", CUP), ("165", CUP)], "NDB 9298: raisins"),
    _food("peas", GRAIN, "मटर, हरी मटर, हरे मटर, matar, hari matar, hare matar",
          [("134", CUP), ("145", CUP)], "NDB 11304 raw, 11312 frozen: green peas"),
    _food("ghee", SOFT, "घी, ghee", [("205", CUP), ("12.8", TBSP)], "NDB 1003: butter oil (ghee)"),
    _food("yogurt", SOFT, "दही, dahi, curd", [("245", CUP)], "NDB 1116: yogurt, plain"),
    _food("water", LIQUID, "पानी, paani, water", [("236.588", CUP)], "1 g per ml by definition"),
    _food("milk", LIQUID, "दूध, doodh, milk", [("244", CUP), ("246", CUP)], "NDB 1077, 1081: milk"),
    _food("oil", LIQUID,
          "तेल, सरसों तेल, तिल तेल, मूंगफली तेल, नारियल तेल, tel, oil, sarson tel, til tel, "
          "moongphali tel, nariyal tel",
          [("216", CUP), ("14", TBSP)], "NDB 4042 to 4584: oils"),
    _food("cream", LIQUID, "क्रीम, फ्रेश क्रीम, cream, fresh cream", [("238", CUP), ("242", CUP)],
          "NDB 1053, 1049: cream, fluid"),
    _food("lemon_juice", LIQUID, "नींबू रस, nimbu ras, neembu ras", [("244", CUP)],
          "NDB 9152: lemon juice"),
    _food("vinegar", LIQUID, "सिरका, sirka, vinegar", [("238", CUP), ("239", CUP)],
          "NDB 2053, 2048: vinegar"),
    _food("honey", LIQUID, "शहद, shahad, honey", [("339", CUP), ("21", TBSP)], "NDB 19296: honey"),
    _food("coconut_milk", LIQUID, "नारियल दूध, कोकोनट मिल्क, nariyal doodh, coconut milk",
          [("226", CUP), ("240", CUP)], "NDB 12118, 12117: coconut milk"),
)


def _by_name() -> dict[frozenset[str], Food]:
    found = {}
    for food in FOODS:
        for name in food.names:
            if found.setdefault(name, food) is not food:
                raise ValueError(f"{sorted(name)} is listed for two foods")
    return found


_FOOD_NAMED = _by_name()


def food_named(name: frozenset[str]) -> Food | None:
    """The food with exactly this name, or None. A longer name is another food."""
    return _FOOD_NAMED.get(plain_name(name))
