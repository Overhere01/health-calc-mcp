"""Health calculators over MCP (stdio). Nothing is stored or sent anywhere by this server.

Run by an MCP client:
    uv --directory <project folder> run python server.py
"""

from typing import Annotated, Literal

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import Field

import formulas as f

Sex = Annotated[Literal["male", "female"], Field(description="sex used by the formula")]
Age = Annotated[float, Field(ge=18, le=120, description="age in years; adults only")]
Weight = Annotated[float, Field(gt=0, le=1500, description="body weight, in weight_unit")]
WeightUnit = Annotated[Literal["kg", "lb"], Field(description="unit of weight")]
Height = Annotated[float, Field(gt=0, le=275, description="height, in height_unit; 5 ft 10 in is 70 in")]
HeightUnit = Annotated[Literal["cm", "in"], Field(description="unit of height")]
Activity = Annotated[
    Literal["sedentary", "light", "moderate", "very_active", "extra_active"],
    Field(description="sedentary x1.2, light x1.375, moderate x1.55, very_active x1.725, extra_active x1.9"),
]

mcp = MCPServer(
    "health-calc",
    instructions=(
        "Exact formulas for adult resting calories, daily calories, macros and kidney filtration (eGFR). "
        "Ask the user for any missing input; never guess one. Results are estimates, not medical advice. "
        "The calorie and macro tools don't fit pregnancy, eating disorders or kidney disease: suggest a "
        "clinician instead. One eGFR result is not a diagnosis."
    ),
)


def _metric(weight: float, weight_unit: str, height: float, height_unit: str) -> tuple[float, float]:
    kg = weight * f.LB_TO_KG if weight_unit == "lb" else weight
    cm = height * f.IN_TO_CM if height_unit == "in" else height
    if not (25 <= kg <= 400 and 100 <= cm <= 250):
        raise ToolError(f"That is {kg:.0f} kg and {cm:.0f} cm, which is not a plausible adult. Check the units.")
    return kg, cm


@mcp.tool()
def bmr(sex: Sex, age: Age, weight: Weight, weight_unit: WeightUnit, height: Height, height_unit: HeightUnit) -> dict[str, float]:
    """Calories burned per day at complete rest (Mifflin-St Jeor)."""
    kg, cm = _metric(weight, weight_unit, height, height_unit)
    return {"bmr_kcal_per_day": round(f.bmr(sex, age, kg, cm), 1)}


@mcp.tool()
def tdee(
    sex: Sex, age: Age, weight: Weight, weight_unit: WeightUnit, height: Height, height_unit: HeightUnit, activity: Activity
) -> dict[str, float]:
    """Calories burned per day including activity, which is also maintenance calories (Mifflin-St Jeor x activity factor)."""
    kg, cm = _metric(weight, weight_unit, height, height_unit)
    return {
        "tdee_kcal_per_day": round(f.tdee(sex, age, kg, cm, activity), 1),
        "activity_factor": f.ACTIVITY[activity],
    }


@mcp.tool()
def macros(
    calories: Annotated[float, Field(ge=1200, le=10000, description="daily calorie target; below 1200 needs a clinician")],
    weight: Weight,
    weight_unit: WeightUnit,
    protein_g_per_kg: Annotated[float, Field(ge=0.8, le=2.5, description="grams of protein per kg of body weight")],
    fat_percent: Annotated[float, Field(ge=15, le=60, description="percent of calories from fat")],
) -> dict[str, float]:
    """Daily grams of protein, fat and carbs: protein from body weight, fat as a share of calories, carbs from the rest."""
    kg = weight * f.LB_TO_KG if weight_unit == "lb" else weight
    try:
        return {k: round(v, 1) for k, v in f.macros(calories, kg, protein_g_per_kg, fat_percent).items()}
    except ValueError as e:
        raise ToolError(str(e)) from e


@mcp.tool()
def egfr(
    sex: Sex,
    age: Age,
    creatinine: Annotated[float, Field(gt=0, description="serum creatinine, in creatinine_unit")],
    creatinine_unit: Annotated[Literal["mg/dL", "umol/L"], Field(description="unit of creatinine")],
) -> dict[str, float]:
    """Estimated kidney filtration rate in mL/min/1.73 m2 (CKD-EPI 2021, race-free)."""
    mg_dl = creatinine / f.UMOL_L_PER_MG_DL if creatinine_unit == "umol/L" else creatinine
    if not 0.2 <= mg_dl <= 25:
        raise ToolError(f"That is {mg_dl:.2f} mg/dL, which is outside 0.2-25. Check the unit.")
    return {"egfr_ml_min_1_73m2": round(f.egfr(sex, age, mg_dl), 1)}


if __name__ == "__main__":
    mcp.run("stdio")
