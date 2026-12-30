"""The four formulas, metric units only. Sources are in README.md."""

LB_TO_KG = 0.45359237
IN_TO_CM = 2.54
UMOL_L_PER_MG_DL = 88.42  # creatinine

ACTIVITY = {
    "sedentary": 1.2,
    "light": 1.375,
    "moderate": 1.55,
    "very_active": 1.725,
    "extra_active": 1.9,
}


def bmr(sex: str, age: float, weight_kg: float, height_cm: float) -> float:
    """Mifflin-St Jeor, kcal/day."""
    return 10 * weight_kg + 6.25 * height_cm - 5 * age + (5 if sex == "male" else -161)


def tdee(sex: str, age: float, weight_kg: float, height_cm: float, activity: str) -> float:
    return bmr(sex, age, weight_kg, height_cm) * ACTIVITY[activity]


def macros(calories: float, weight_kg: float, protein_g_per_kg: float, fat_percent: float) -> dict[str, float]:
    """Protein from body weight, fat as a share of calories, carbs from what is left."""
    protein = weight_kg * protein_g_per_kg
    fat = calories * fat_percent / 100 / 9
    carbs = (calories - protein * 4 - fat * 9) / 4
    if carbs < 0:
        raise ValueError("Protein and fat already exceed the calorie target. Lower one of them.")
    return {"protein_g": protein, "fat_g": fat, "carbs_g": carbs}


def egfr(sex: str, age: float, creatinine_mg_dl: float) -> float:
    """CKD-EPI 2021 (race-free), mL/min/1.73 m2."""
    kappa, alpha = (0.7, -0.241) if sex == "female" else (0.9, -0.302)
    ratio = creatinine_mg_dl / kappa
    value = 142 * min(ratio, 1) ** alpha * max(ratio, 1) ** -1.2 * 0.9938**age
    return value * 1.012 if sex == "female" else value
