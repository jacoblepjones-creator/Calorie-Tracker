"""Data models for the calorie-tracking AI app.

These Pydantic models define exactly what data flows through the app:
what the AI returns, what the food database stores, and what the
/analyze-meal endpoint sends back to the user.
"""

from typing import Literal

from pydantic import BaseModel, Field


class FoodItem(BaseModel):
    """One food item detected in a meal photo."""

    detected_name: str = Field(
        description="Name of the food the AI detected, e.g. 'Grilled Chicken Breast'"
    )
    estimated_weight_g: float = Field(
        gt=0, description="Estimated weight of this item in grams"
    )
    estimated_cups: float = Field(
        default=0, ge=0, description="Estimated volume of this item in US cups (0 if unknown)"
    )
    confidence_score: float = Field(
        ge=0.0, le=1.0, description="How sure the AI is, from 0.0 to 1.0"
    )
    calories: float = Field(ge=0, description="Calories for this item")
    protein_g: float = Field(ge=0, description="Protein in grams")
    carbs_g: float = Field(ge=0, description="Carbohydrates in grams")
    fat_g: float = Field(ge=0, description="Fat in grams")
    verification_status: Literal["verified", "ai_estimated"] = Field(
        description=(
            "'verified' means the name matched our local food database, so we used "
            "its trusted nutrition data. 'ai_estimated' means no match, so we used "
            "the AI's best guess."
        )
    )


class MealAnalysis(BaseModel):
    """The full result returned by POST /analyze-meal."""

    meal_title: str = Field(description="Short title for the meal, e.g. 'Chicken and Rice Bowl'")
    items: list[FoodItem] = Field(description="Every food item detected in the photo")
    total_calories: float = Field(ge=0)
    total_protein_g: float = Field(ge=0)
    total_carbs_g: float = Field(ge=0)
    total_fat_g: float = Field(ge=0)
