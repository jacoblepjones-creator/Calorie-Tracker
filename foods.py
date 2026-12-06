"""Searchable preloaded food database for manual logging.

Each entry carries macros per 100g plus a typical serving, so the UI's
portion editor can convert between grams, ounces, cups and servings.
Values are standard USDA-style averages — good enough for logging, and
every entry is marked as a database value (not AI estimated).
"""

import re

from foods_catalog import EXTRA_FOODS
from foods_whole_5000 import WHOLE_FOODS_5000

# name, kcal/protein/carbs/fat per 100g, typical serving label + grams,
# optional grams-per-cup for the cup unit.
BASE_FOODS = [
    # ---- breakfast ----
    {"name": "Oatmeal, dry", "kcal": 389, "protein": 16.9, "carbs": 66.3, "fat": 6.9, "serving": "1/2 cup dry", "serving_g": 40, "cup_g": 80},
    {"name": "Corn flakes", "kcal": 357, "protein": 7.5, "carbs": 84.0, "fat": 0.4, "serving": "1 cup", "serving_g": 30, "cup_g": 30},
    {"name": "Cheerios", "kcal": 371, "protein": 12.1, "carbs": 73.2, "fat": 6.7, "serving": "1 cup", "serving_g": 39, "cup_g": 39},
    {"name": "Pancakes", "kcal": 227, "protein": 6.4, "carbs": 38.6, "fat": 6.1, "serving": "1 pancake", "serving_g": 60},
    {"name": "Waffles", "kcal": 273, "protein": 7.5, "carbs": 37.4, "fat": 10.4, "serving": "1 waffle", "serving_g": 75},
    {"name": "Bagel", "kcal": 275, "protein": 10.5, "carbs": 53.4, "fat": 1.6, "serving": "1 bagel", "serving_g": 95},
    # ---- proteins ----
    {"name": "Chicken breast, grilled", "kcal": 165, "protein": 31.0, "carbs": 0.0, "fat": 3.6, "serving": "1 fillet", "serving_g": 150},
    {"name": "Chicken thigh, grilled", "kcal": 209, "protein": 26.0, "carbs": 0.0, "fat": 10.9, "serving": "1 thigh", "serving_g": 120},
    {"name": "Turkey breast", "kcal": 135, "protein": 30.1, "carbs": 0.0, "fat": 0.7, "serving": "4 oz", "serving_g": 113},
    {"name": "Ground beef 80%", "kcal": 254, "protein": 17.2, "carbs": 0.0, "fat": 20.0, "serving": "1 patty", "serving_g": 113},
    {"name": "Salmon, baked", "kcal": 208, "protein": 20.4, "carbs": 0.0, "fat": 13.4, "serving": "1 fillet", "serving_g": 150},
    {"name": "Tuna, canned in water", "kcal": 108, "protein": 23.6, "carbs": 0.0, "fat": 1.0, "serving": "1 can", "serving_g": 142},
    {"name": "Shrimp", "kcal": 99, "protein": 24.0, "carbs": 0.2, "fat": 0.3, "serving": "12 shrimp", "serving_g": 120},
    {"name": "Pork chop", "kcal": 231, "protein": 24.3, "carbs": 0.0, "fat": 14.3, "serving": "1 chop", "serving_g": 150},
    {"name": "Eggs, whole", "kcal": 155, "protein": 12.6, "carbs": 1.1, "fat": 11.0, "serving": "1 egg", "serving_g": 50},
    {"name": "Egg whites", "kcal": 52, "protein": 10.9, "carbs": 0.7, "fat": 0.2, "serving": "3 whites", "serving_g": 99},
    {"name": "Tofu, firm", "kcal": 76, "protein": 8.1, "carbs": 1.9, "fat": 4.8, "serving": "1/2 block", "serving_g": 126},
    {"name": "Black beans, cooked", "kcal": 132, "protein": 8.9, "carbs": 23.7, "fat": 0.5, "serving": "1/2 cup", "serving_g": 86, "cup_g": 172},
    {"name": "Lentils, cooked", "kcal": 116, "protein": 9.0, "carbs": 20.1, "fat": 0.4, "serving": "1/2 cup", "serving_g": 99, "cup_g": 198},
    {"name": "Chickpeas, cooked", "kcal": 164, "protein": 9.0, "carbs": 27.4, "fat": 2.6, "serving": "1/2 cup", "serving_g": 82, "cup_g": 164},
    {"name": "Peanut butter", "kcal": 588, "protein": 25.1, "carbs": 20.0, "fat": 50.0, "serving": "2 tbsp", "serving_g": 32},
    {"name": "Almonds", "kcal": 579, "protein": 21.2, "carbs": 21.6, "fat": 49.9, "serving": "1 oz", "serving_g": 28},
    # ---- grains ----
    {"name": "White rice, cooked", "kcal": 130, "protein": 2.7, "carbs": 28.0, "fat": 0.3, "serving": "1 cup", "serving_g": 158, "cup_g": 158},
    {"name": "Brown rice, cooked", "kcal": 123, "protein": 2.7, "carbs": 25.6, "fat": 1.0, "serving": "1 cup", "serving_g": 195, "cup_g": 195},
    {"name": "Jasmine rice, cooked", "kcal": 130, "protein": 2.7, "carbs": 28.2, "fat": 0.3, "serving": "1 cup", "serving_g": 158, "cup_g": 158},
    {"name": "Pasta, cooked", "kcal": 131, "protein": 5.2, "carbs": 25.0, "fat": 1.1, "serving": "1 cup", "serving_g": 140, "cup_g": 140},
    {"name": "Quinoa, cooked", "kcal": 120, "protein": 4.4, "carbs": 21.3, "fat": 1.9, "serving": "1 cup", "serving_g": 185, "cup_g": 185},
    {"name": "White bread", "kcal": 265, "protein": 9.0, "carbs": 49.0, "fat": 3.2, "serving": "1 slice", "serving_g": 28},
    {"name": "Whole wheat bread", "kcal": 247, "protein": 13.0, "carbs": 41.0, "fat": 4.2, "serving": "1 slice", "serving_g": 28},
    {"name": "Flour tortilla", "kcal": 310, "protein": 8.0, "carbs": 52.0, "fat": 8.4, "serving": "1 tortilla", "serving_g": 42},
    # ---- fruits ----
    {"name": "Banana", "kcal": 89, "protein": 1.1, "carbs": 22.8, "fat": 0.3, "serving": "1 banana", "serving_g": 118},
    {"name": "Apple", "kcal": 52, "protein": 0.3, "carbs": 13.8, "fat": 0.2, "serving": "1 apple", "serving_g": 182},
    {"name": "Orange", "kcal": 47, "protein": 0.9, "carbs": 11.8, "fat": 0.1, "serving": "1 orange", "serving_g": 131},
    {"name": "Strawberries", "kcal": 32, "protein": 0.7, "carbs": 7.7, "fat": 0.3, "serving": "1 cup", "serving_g": 144, "cup_g": 144},
    {"name": "Blueberries", "kcal": 57, "protein": 0.7, "carbs": 14.5, "fat": 0.3, "serving": "1 cup", "serving_g": 148, "cup_g": 148},
    {"name": "Grapes", "kcal": 69, "protein": 0.7, "carbs": 18.1, "fat": 0.2, "serving": "1 cup", "serving_g": 151, "cup_g": 151},
    {"name": "Avocado", "kcal": 160, "protein": 2.0, "carbs": 8.5, "fat": 14.7, "serving": "1/2 avocado", "serving_g": 75},
    {"name": "Mango", "kcal": 60, "protein": 0.8, "carbs": 15.0, "fat": 0.4, "serving": "1 cup", "serving_g": 165, "cup_g": 165},
    # ---- vegetables ----
    {"name": "Broccoli", "kcal": 34, "protein": 2.8, "carbs": 6.6, "fat": 0.4, "serving": "1 cup", "serving_g": 91, "cup_g": 91},
    {"name": "Carrots", "kcal": 41, "protein": 0.9, "carbs": 9.6, "fat": 0.2, "serving": "1 carrot", "serving_g": 61},
    {"name": "Spinach", "kcal": 23, "protein": 2.9, "carbs": 3.6, "fat": 0.4, "serving": "1 cup", "serving_g": 30, "cup_g": 30},
    {"name": "Sweet potato", "kcal": 86, "protein": 1.6, "carbs": 20.1, "fat": 0.1, "serving": "1 potato", "serving_g": 130},
    {"name": "Potato, baked", "kcal": 77, "protein": 2.0, "carbs": 17.5, "fat": 0.1, "serving": "1 potato", "serving_g": 150},
    {"name": "Corn", "kcal": 96, "protein": 3.4, "carbs": 21.0, "fat": 1.5, "serving": "1 cup", "serving_g": 154, "cup_g": 154},
    {"name": "Green beans", "kcal": 31, "protein": 1.8, "carbs": 7.0, "fat": 0.2, "serving": "1 cup", "serving_g": 100, "cup_g": 100},
    {"name": "Bell pepper", "kcal": 31, "protein": 1.0, "carbs": 6.0, "fat": 0.3, "serving": "1 pepper", "serving_g": 119},
    {"name": "Cucumber", "kcal": 15, "protein": 0.7, "carbs": 3.6, "fat": 0.1, "serving": "1 cup", "serving_g": 104, "cup_g": 104},
    {"name": "Tomato", "kcal": 18, "protein": 0.9, "carbs": 3.9, "fat": 0.2, "serving": "1 tomato", "serving_g": 123},
    # ---- snacks ----
    {"name": "Potato chips", "kcal": 536, "protein": 7.0, "carbs": 53.8, "fat": 34.6, "serving": "1 oz", "serving_g": 28},
    {"name": "Tortilla chips", "kcal": 501, "protein": 7.3, "carbs": 63.8, "fat": 25.4, "serving": "1 oz", "serving_g": 28},
    {"name": "Popcorn, air-popped", "kcal": 387, "protein": 12.9, "carbs": 77.8, "fat": 4.5, "serving": "3 cups", "serving_g": 24, "cup_g": 8},
    {"name": "Pretzels", "kcal": 380, "protein": 11.8, "carbs": 79.4, "fat": 3.5, "serving": "1 oz", "serving_g": 28},
    {"name": "Granola bar", "kcal": 471, "protein": 9.8, "carbs": 64.4, "fat": 20.9, "serving": "1 bar", "serving_g": 42},
    {"name": "Chocolate chip cookies", "kcal": 488, "protein": 5.4, "carbs": 66.3, "fat": 25.8, "serving": "1 cookie", "serving_g": 16},
    {"name": "Oreos", "kcal": 481, "protein": 4.9, "carbs": 71.0, "fat": 21.0, "serving": "3 cookies", "serving_g": 34},
    {"name": "Vanilla ice cream", "kcal": 207, "protein": 3.5, "carbs": 23.6, "fat": 11.0, "serving": "1/2 cup", "serving_g": 66, "cup_g": 132},
    {"name": "Trail mix", "kcal": 462, "protein": 13.8, "carbs": 44.8, "fat": 29.9, "serving": "1 oz", "serving_g": 28},
    {"name": "Hummus", "kcal": 177, "protein": 4.9, "carbs": 14.3, "fat": 10.9, "serving": "2 tbsp", "serving_g": 30},
    # ---- dairy ----
    {"name": "Greek yogurt, plain", "kcal": 59, "protein": 10.0, "carbs": 3.6, "fat": 0.4, "serving": "3/4 cup", "serving_g": 170, "cup_g": 227},
    {"name": "Cheddar cheese", "kcal": 404, "protein": 23.0, "carbs": 3.4, "fat": 33.1, "serving": "1 oz", "serving_g": 28},
    {"name": "Mozzarella", "kcal": 280, "protein": 17.8, "carbs": 3.1, "fat": 22.1, "serving": "1 oz", "serving_g": 28},
    {"name": "Parmesan", "kcal": 431, "protein": 38.5, "carbs": 4.1, "fat": 28.8, "serving": "1 tbsp", "serving_g": 5},
    {"name": "Cream cheese", "kcal": 342, "protein": 5.9, "carbs": 4.1, "fat": 34.2, "serving": "2 tbsp", "serving_g": 29},
    {"name": "Butter", "kcal": 717, "protein": 0.9, "carbs": 0.1, "fat": 81.1, "serving": "1 tbsp", "serving_g": 14},
    {"name": "Olive oil", "kcal": 884, "protein": 0.0, "carbs": 0.0, "fat": 100.0, "serving": "1 tbsp", "serving_g": 14},
    # ---- drinks ----
    {"name": "Coca-Cola", "kcal": 42, "protein": 0.0, "carbs": 10.6, "fat": 0.0, "serving": "1 can", "serving_g": 355},
    {"name": "Orange juice", "kcal": 45, "protein": 0.7, "carbs": 10.4, "fat": 0.2, "serving": "1 cup", "serving_g": 248, "cup_g": 248},
    {"name": "Apple juice", "kcal": 46, "protein": 0.1, "carbs": 11.3, "fat": 0.1, "serving": "1 cup", "serving_g": 248, "cup_g": 248},
    {"name": "Whole milk", "kcal": 61, "protein": 3.2, "carbs": 4.8, "fat": 3.3, "serving": "1 cup", "serving_g": 244, "cup_g": 244},
    {"name": "Skim milk", "kcal": 34, "protein": 3.4, "carbs": 5.0, "fat": 0.1, "serving": "1 cup", "serving_g": 244, "cup_g": 244},
    {"name": "Chocolate milk", "kcal": 63, "protein": 3.2, "carbs": 9.5, "fat": 2.5, "serving": "1 cup", "serving_g": 244, "cup_g": 244},
    {"name": "Gatorade", "kcal": 26, "protein": 0.0, "carbs": 6.5, "fat": 0.0, "serving": "1 bottle", "serving_g": 591},
    {"name": "Coffee, black", "kcal": 2, "protein": 0.3, "carbs": 0.0, "fat": 0.0, "serving": "1 cup", "serving_g": 237, "cup_g": 237},
    {"name": "Latte", "kcal": 47, "protein": 3.1, "carbs": 4.6, "fat": 2.2, "serving": "1 cup", "serving_g": 240, "cup_g": 240},
    # ---- fast food ----
    {"name": "Big Mac", "kcal": 257, "protein": 11.8, "carbs": 20.1, "fat": 15.0, "serving": "1 burger", "serving_g": 220},
    {"name": "Quarter Pounder", "kcal": 262, "protein": 13.7, "carbs": 19.7, "fat": 14.9, "serving": "1 burger", "serving_g": 200},
    {"name": "Cheeseburger", "kcal": 303, "protein": 15.5, "carbs": 26.9, "fat": 14.5, "serving": "1 burger", "serving_g": 150},
    {"name": "Whopper", "kcal": 275, "protein": 12.3, "carbs": 21.6, "fat": 15.8, "serving": "1 burger", "serving_g": 290},
    {"name": "McDonald's fries", "kcal": 323, "protein": 3.4, "carbs": 43.8, "fat": 15.5, "serving": "medium", "serving_g": 117},
    {"name": "Chicken McNuggets", "kcal": 302, "protein": 15.7, "carbs": 16.7, "fat": 18.9, "serving": "6 nuggets", "serving_g": 96},
    {"name": "Chicken tenders", "kcal": 290, "protein": 18.4, "carbs": 16.6, "fat": 16.4, "serving": "3 tenders", "serving_g": 120},
    {"name": "KFC fried chicken", "kcal": 280, "protein": 28.4, "carbs": 9.4, "fat": 14.6, "serving": "1 piece", "serving_g": 160},
    {"name": "Chicken wings, buffalo", "kcal": 290, "protein": 27.2, "carbs": 0.0, "fat": 18.9, "serving": "4 wings", "serving_g": 120},
    {"name": "Mozzarella sticks", "kcal": 319, "protein": 14.9, "carbs": 30.9, "fat": 15.4, "serving": "4 sticks", "serving_g": 112},
    {"name": "Onion rings", "kcal": 411, "protein": 7.0, "carbs": 40.7, "fat": 25.6, "serving": "1 serving", "serving_g": 85},
    {"name": "Tater tots", "kcal": 271, "protein": 3.4, "carbs": 32.9, "fat": 14.9, "serving": "1 serving", "serving_g": 85},
    {"name": "Hash browns", "kcal": 272, "protein": 2.9, "carbs": 31.9, "fat": 15.9, "serving": "1 patty", "serving_g": 65},
    {"name": "Taco Bell crunchy taco", "kcal": 226, "protein": 9.2, "carbs": 21.4, "fat": 12.2, "serving": "1 taco", "serving_g": 78},
    {"name": "Burrito, bean & cheese", "kcal": 207, "protein": 8.5, "carbs": 33.7, "fat": 4.8, "serving": "1 burrito", "serving_g": 187},
    {"name": "Burrito bowl, chicken", "kcal": 143, "protein": 9.8, "carbs": 16.4, "fat": 4.6, "serving": "1 bowl", "serving_g": 400},
    {"name": "Quesadilla, cheese", "kcal": 308, "protein": 12.4, "carbs": 28.4, "fat": 16.1, "serving": "1 quesadilla", "serving_g": 150},
    {"name": "Nachos", "kcal": 343, "protein": 8.9, "carbs": 36.9, "fat": 18.4, "serving": "1 serving", "serving_g": 120},
    {"name": "Pizza slice, pepperoni", "kcal": 298, "protein": 12.7, "carbs": 33.7, "fat": 12.4, "serving": "1 slice", "serving_g": 100},
    {"name": "Pizza slice, cheese", "kcal": 272, "protein": 11.3, "carbs": 33.9, "fat": 9.9, "serving": "1 slice", "serving_g": 100},
    {"name": "Hot dog", "kcal": 290, "protein": 10.4, "carbs": 22.9, "fat": 18.5, "serving": "1 hot dog", "serving_g": 98},
    {"name": "Sub sandwich, turkey", "kcal": 175, "protein": 9.0, "carbs": 26.0, "fat": 4.0, "serving": "6 inch", "serving_g": 200},
    {"name": "Grilled cheese", "kcal": 314, "protein": 10.9, "carbs": 33.9, "fat": 15.4, "serving": "1 sandwich", "serving_g": 90},
    {"name": "PB&J sandwich", "kcal": 330, "protein": 9.9, "carbs": 44.9, "fat": 13.4, "serving": "1 sandwich", "serving_g": 100},
    {"name": "BLT sandwich", "kcal": 195, "protein": 8.9, "carbs": 22.4, "fat": 8.4, "serving": "1 sandwich", "serving_g": 150},
    {"name": "Club sandwich", "kcal": 215, "protein": 11.9, "carbs": 20.4, "fat": 9.4, "serving": "1 sandwich", "serving_g": 200},
    # ---- asian / mexican ----
    {"name": "Sushi, salmon roll", "kcal": 142, "protein": 6.3, "carbs": 24.4, "fat": 2.9, "serving": "8 pieces", "serving_g": 180},
    {"name": "Pad thai", "kcal": 158, "protein": 7.5, "carbs": 22.4, "fat": 4.6, "serving": "1 cup", "serving_g": 200, "cup_g": 200},
    {"name": "Fried rice", "kcal": 163, "protein": 4.4, "carbs": 28.4, "fat": 3.5, "serving": "1 cup", "serving_g": 160, "cup_g": 160},
    {"name": "Lo mein", "kcal": 139, "protein": 5.4, "carbs": 22.8, "fat": 3.2, "serving": "1 cup", "serving_g": 160, "cup_g": 160},
    {"name": "General Tso's chicken", "kcal": 195, "protein": 13.9, "carbs": 17.4, "fat": 7.4, "serving": "1 cup", "serving_g": 200, "cup_g": 200},
    {"name": "Orange chicken", "kcal": 225, "protein": 12.4, "carbs": 21.8, "fat": 9.9, "serving": "1 cup", "serving_g": 180, "cup_g": 180},
    {"name": "Ramen, instant prepared", "kcal": 120, "protein": 3.5, "carbs": 18.5, "fat": 3.8, "serving": "1 pack", "serving_g": 300},
    {"name": "Tacos, chicken soft", "kcal": 178, "protein": 11.9, "carbs": 18.4, "fat": 6.5, "serving": "1 taco", "serving_g": 90},
    {"name": "Mac and cheese", "kcal": 164, "protein": 6.5, "carbs": 19.4, "fat": 7.0, "serving": "1 cup", "serving_g": 200, "cup_g": 200},
    {"name": "Lasagna", "kcal": 163, "protein": 9.9, "carbs": 14.9, "fat": 7.2, "serving": "1 cup", "serving_g": 200, "cup_g": 200},
    {"name": "Spaghetti & meatballs", "kcal": 148, "protein": 7.9, "carbs": 19.4, "fat": 4.4, "serving": "1 cup", "serving_g": 220, "cup_g": 220},
    # ---- cereals ----
    {"name": "Frosted Flakes", "kcal": 376, "protein": 4.4, "carbs": 88.4, "fat": 0.6, "serving": "1 cup", "serving_g": 38, "cup_g": 38},
    {"name": "Froot Loops", "kcal": 375, "protein": 4.9, "carbs": 86.4, "fat": 4.5, "serving": "1 cup", "serving_g": 39, "cup_g": 39},
    {"name": "Lucky Charms", "kcal": 380, "protein": 6.4, "carbs": 82.8, "fat": 5.4, "serving": "1 cup", "serving_g": 36, "cup_g": 36},
    {"name": "Raisin Bran", "kcal": 335, "protein": 7.9, "carbs": 80.4, "fat": 2.4, "serving": "1 cup", "serving_g": 61, "cup_g": 61},
    {"name": "Honey Nut Cheerios", "kcal": 376, "protein": 8.9, "carbs": 79.4, "fat": 6.3, "serving": "1 cup", "serving_g": 36, "cup_g": 36},
    {"name": "Special K", "kcal": 377, "protein": 14.4, "carbs": 81.4, "fat": 1.6, "serving": "1.5 cups", "serving_g": 46, "cup_g": 31},
    {"name": "Cinnamon Toast Crunch", "kcal": 406, "protein": 5.9, "carbs": 78.4, "fat": 10.4, "serving": "1 cup", "serving_g": 41, "cup_g": 41},
    {"name": "Granola", "kcal": 471, "protein": 10.1, "carbs": 64.4, "fat": 20.9, "serving": "1/2 cup", "serving_g": 61, "cup_g": 122},
    # ---- candy & snacks ----
    {"name": "Snickers", "kcal": 488, "protein": 9.6, "carbs": 61.2, "fat": 24.7, "serving": "1 bar", "serving_g": 53},
    {"name": "M&M's, milk chocolate", "kcal": 492, "protein": 7.4, "carbs": 70.4, "fat": 23.9, "serving": "1 pack", "serving_g": 48},
    {"name": "Skittles", "kcal": 405, "protein": 0.0, "carbs": 90.7, "fat": 4.4, "serving": "1 pack", "serving_g": 62},
    {"name": "Reese's cups", "kcal": 522, "protein": 10.4, "carbs": 54.4, "fat": 30.4, "serving": "2 cups", "serving_g": 42},
    {"name": "Kit Kat", "kcal": 521, "protein": 7.3, "carbs": 62.1, "fat": 27.4, "serving": "1 bar", "serving_g": 42},
    {"name": "Twix", "kcal": 502, "protein": 4.9, "carbs": 64.9, "fat": 25.4, "serving": "1 bar", "serving_g": 51},
    {"name": "Gummy bears", "kcal": 343, "protein": 6.7, "carbs": 77.3, "fat": 0.1, "serving": "1 pack", "serving_g": 100},
    {"name": "Sour Patch Kids", "kcal": 367, "protein": 0.0, "carbs": 91.7, "fat": 0.0, "serving": "1 pack", "serving_g": 64},
    {"name": "Starburst", "kcal": 400, "protein": 0.0, "carbs": 96.0, "fat": 4.4, "serving": "1 pack", "serving_g": 59},
    {"name": "Hershey's milk chocolate", "kcal": 534, "protein": 7.5, "carbs": 59.4, "fat": 32.1, "serving": "1 bar", "serving_g": 43},
    {"name": "Doritos, nacho cheese", "kcal": 498, "protein": 7.9, "carbs": 60.4, "fat": 26.4, "serving": "1 oz", "serving_g": 28},
    {"name": "Cheetos", "kcal": 536, "protein": 8.6, "carbs": 56.9, "fat": 33.4, "serving": "1 oz", "serving_g": 28},
    {"name": "Pringles", "kcal": 532, "protein": 7.1, "carbs": 53.1, "fat": 35.6, "serving": "1 oz", "serving_g": 28},
    {"name": "Goldfish", "kcal": 464, "protein": 11.4, "carbs": 63.4, "fat": 19.6, "serving": "1 oz", "serving_g": 30},
    {"name": "Ritz crackers", "kcal": 504, "protein": 7.4, "carbs": 66.4, "fat": 24.4, "serving": "5 crackers", "serving_g": 16},
    {"name": "Wheat Thins", "kcal": 439, "protein": 8.9, "carbs": 68.4, "fat": 15.4, "serving": "1 oz", "serving_g": 31},
    {"name": "Nutella", "kcal": 539, "protein": 6.3, "carbs": 57.5, "fat": 30.9, "serving": "2 tbsp", "serving_g": 37},
    {"name": "Fruit snacks", "kcal": 346, "protein": 4.6, "carbs": 80.8, "fat": 0.0, "serving": "1 pouch", "serving_g": 23},
    {"name": "Rice Krispies treat", "kcal": 401, "protein": 4.1, "carbs": 84.9, "fat": 6.5, "serving": "1 bar", "serving_g": 22},
    # ---- bakery ----
    {"name": "Glazed donut", "kcal": 452, "protein": 4.9, "carbs": 51.4, "fat": 25.3, "serving": "1 donut", "serving_g": 60},
    {"name": "Chocolate donut", "kcal": 450, "protein": 5.1, "carbs": 50.9, "fat": 25.9, "serving": "1 donut", "serving_g": 70},
    {"name": "Croissant", "kcal": 406, "protein": 8.2, "carbs": 45.8, "fat": 21.4, "serving": "1 croissant", "serving_g": 67},
    {"name": "Blueberry muffin", "kcal": 377, "protein": 5.4, "carbs": 54.9, "fat": 16.1, "serving": "1 muffin", "serving_g": 110},
    {"name": "Chocolate muffin", "kcal": 398, "protein": 5.9, "carbs": 54.9, "fat": 17.9, "serving": "1 muffin", "serving_g": 110},
    {"name": "Cinnamon roll", "kcal": 360, "protein": 5.9, "carbs": 55.9, "fat": 12.9, "serving": "1 roll", "serving_g": 90},
    {"name": "Banana bread", "kcal": 326, "protein": 4.3, "carbs": 54.9, "fat": 10.4, "serving": "1 slice", "serving_g": 60},
    {"name": "Brownie", "kcal": 466, "protein": 6.2, "carbs": 61.9, "fat": 24.4, "serving": "1 brownie", "serving_g": 60},
    {"name": "Cheesecake", "kcal": 321, "protein": 5.5, "carbs": 25.5, "fat": 22.5, "serving": "1 slice", "serving_g": 125},
    {"name": "Apple pie", "kcal": 265, "protein": 2.4, "carbs": 37.9, "fat": 12.5, "serving": "1 slice", "serving_g": 125},
    {"name": "Cupcake, vanilla", "kcal": 380, "protein": 3.9, "carbs": 60.9, "fat": 14.4, "serving": "1 cupcake", "serving_g": 70},
    {"name": "English muffin", "kcal": 235, "protein": 7.7, "carbs": 44.8, "fat": 1.9, "serving": "1 muffin", "serving_g": 57},
    {"name": "Pita bread", "kcal": 275, "protein": 9.1, "carbs": 55.7, "fat": 1.2, "serving": "1 pita", "serving_g": 60},
    {"name": "Naan", "kcal": 310, "protein": 9.0, "carbs": 56.0, "fat": 5.1, "serving": "1 naan", "serving_g": 90},
    {"name": "Cornbread", "kcal": 330, "protein": 7.0, "carbs": 57.5, "fat": 9.6, "serving": "1 piece", "serving_g": 60},
    {"name": "Biscuit", "kcal": 353, "protein": 7.1, "carbs": 45.4, "fat": 16.4, "serving": "1 biscuit", "serving_g": 60},
    # ---- more drinks ----
    {"name": "Red Bull", "kcal": 45, "protein": 0.3, "carbs": 11.3, "fat": 0.1, "serving": "1 can", "serving_g": 250},
    {"name": "Monster energy", "kcal": 42, "protein": 0.0, "carbs": 10.6, "fat": 0.0, "serving": "1 can", "serving_g": 473},
    {"name": "Pepsi", "kcal": 42, "protein": 0.0, "carbs": 10.9, "fat": 0.0, "serving": "1 can", "serving_g": 355},
    {"name": "Sprite", "kcal": 40, "protein": 0.0, "carbs": 10.1, "fat": 0.0, "serving": "1 can", "serving_g": 355},
    {"name": "Dr Pepper", "kcal": 42, "protein": 0.0, "carbs": 10.8, "fat": 0.0, "serving": "1 can", "serving_g": 355},
    {"name": "Lemonade", "kcal": 40, "protein": 0.0, "carbs": 10.4, "fat": 0.0, "serving": "1 cup", "serving_g": 248, "cup_g": 248},
    {"name": "Sweet tea", "kcal": 32, "protein": 0.0, "carbs": 8.0, "fat": 0.0, "serving": "1 cup", "serving_g": 240, "cup_g": 240},
    {"name": "Hot chocolate", "kcal": 77, "protein": 3.5, "carbs": 10.8, "fat": 2.3, "serving": "1 cup", "serving_g": 250, "cup_g": 250},
    {"name": "Milkshake, vanilla", "kcal": 112, "protein": 3.5, "carbs": 17.9, "fat": 3.4, "serving": "1 cup", "serving_g": 200, "cup_g": 200},
    {"name": "Smoothie, strawberry banana", "kcal": 58, "protein": 1.2, "carbs": 13.9, "fat": 0.3, "serving": "1 cup", "serving_g": 240, "cup_g": 240},
    {"name": "Protein shake", "kcal": 38, "protein": 7.5, "carbs": 1.9, "fat": 0.5, "serving": "1 bottle", "serving_g": 330},
    {"name": "Coconut water", "kcal": 19, "protein": 0.7, "carbs": 3.7, "fat": 0.2, "serving": "1 cup", "serving_g": 240, "cup_g": 240},
    {"name": "Cranberry juice", "kcal": 46, "protein": 0.4, "carbs": 12.2, "fat": 0.1, "serving": "1 cup", "serving_g": 253, "cup_g": 253},
    {"name": "Grape juice", "kcal": 60, "protein": 0.6, "carbs": 15.1, "fat": 0.1, "serving": "1 cup", "serving_g": 253, "cup_g": 253},
    {"name": "Iced coffee, sweetened", "kcal": 35, "protein": 0.6, "carbs": 8.2, "fat": 0.1, "serving": "1 cup", "serving_g": 240, "cup_g": 240},
    # ---- condiments & sauces ----
    {"name": "Ketchup", "kcal": 101, "protein": 1.7, "carbs": 26.7, "fat": 0.3, "serving": "1 tbsp", "serving_g": 17},
    {"name": "Mayonnaise", "kcal": 680, "protein": 1.0, "carbs": 0.6, "fat": 74.9, "serving": "1 tbsp", "serving_g": 14},
    {"name": "Mustard", "kcal": 72, "protein": 4.4, "carbs": 5.8, "fat": 3.3, "serving": "1 tsp", "serving_g": 5},
    {"name": "Ranch dressing", "kcal": 484, "protein": 1.2, "carbs": 5.7, "fat": 50.9, "serving": "2 tbsp", "serving_g": 30},
    {"name": "BBQ sauce", "kcal": 172, "protein": 0.9, "carbs": 41.4, "fat": 0.6, "serving": "2 tbsp", "serving_g": 36},
    {"name": "Soy sauce", "kcal": 53, "protein": 8.1, "carbs": 4.9, "fat": 0.1, "serving": "1 tbsp", "serving_g": 18},
    {"name": "Hot sauce", "kcal": 11, "protein": 0.7, "carbs": 2.0, "fat": 0.1, "serving": "1 tsp", "serving_g": 5},
    {"name": "Salsa", "kcal": 36, "protein": 1.5, "carbs": 6.6, "fat": 0.2, "serving": "2 tbsp", "serving_g": 35},
    {"name": "Guacamole", "kcal": 160, "protein": 2.0, "carbs": 8.5, "fat": 14.7, "serving": "1/4 cup", "serving_g": 60},
    {"name": "Honey", "kcal": 304, "protein": 0.3, "carbs": 82.4, "fat": 0.0, "serving": "1 tbsp", "serving_g": 21},
    {"name": "Maple syrup", "kcal": 260, "protein": 0.0, "carbs": 67.0, "fat": 0.2, "serving": "1 tbsp", "serving_g": 20},
    {"name": "Jam", "kcal": 278, "protein": 0.4, "carbs": 72.0, "fat": 0.1, "serving": "1 tbsp", "serving_g": 20},
    # ---- more fruits ----
    {"name": "Watermelon", "kcal": 30, "protein": 0.6, "carbs": 7.6, "fat": 0.2, "serving": "1 cup", "serving_g": 152, "cup_g": 152},
    {"name": "Pineapple", "kcal": 50, "protein": 0.5, "carbs": 13.1, "fat": 0.1, "serving": "1 cup", "serving_g": 165, "cup_g": 165},
    {"name": "Peach", "kcal": 39, "protein": 0.9, "carbs": 9.5, "fat": 0.3, "serving": "1 peach", "serving_g": 150},
    {"name": "Pear", "kcal": 57, "protein": 0.4, "carbs": 15.2, "fat": 0.1, "serving": "1 pear", "serving_g": 178},
    {"name": "Kiwi", "kcal": 61, "protein": 1.1, "carbs": 14.7, "fat": 0.5, "serving": "1 kiwi", "serving_g": 69},
    {"name": "Cherries", "kcal": 63, "protein": 1.1, "carbs": 16.0, "fat": 0.2, "serving": "1 cup", "serving_g": 138, "cup_g": 138},
    {"name": "Raspberries", "kcal": 52, "protein": 1.2, "carbs": 11.9, "fat": 0.7, "serving": "1 cup", "serving_g": 123, "cup_g": 123},
    {"name": "Blackberries", "kcal": 43, "protein": 1.4, "carbs": 9.6, "fat": 0.5, "serving": "1 cup", "serving_g": 144, "cup_g": 144},
    # ---- more vegetables ----
    {"name": "Celery", "kcal": 16, "protein": 0.7, "carbs": 3.0, "fat": 0.2, "serving": "1 stalk", "serving_g": 40},
    {"name": "Mushrooms", "kcal": 22, "protein": 3.1, "carbs": 3.3, "fat": 0.3, "serving": "1 cup", "serving_g": 70, "cup_g": 70},
    {"name": "Zucchini", "kcal": 17, "protein": 1.2, "carbs": 3.1, "fat": 0.3, "serving": "1 cup", "serving_g": 124, "cup_g": 124},
    {"name": "Asparagus", "kcal": 20, "protein": 2.2, "carbs": 3.9, "fat": 0.1, "serving": "1 cup", "serving_g": 134, "cup_g": 134},
    {"name": "Cauliflower", "kcal": 25, "protein": 1.9, "carbs": 5.0, "fat": 0.3, "serving": "1 cup", "serving_g": 107, "cup_g": 107},
    {"name": "Brussels sprouts", "kcal": 43, "protein": 3.4, "carbs": 9.0, "fat": 0.3, "serving": "1 cup", "serving_g": 88, "cup_g": 88},
    {"name": "Kale", "kcal": 49, "protein": 4.3, "carbs": 8.8, "fat": 0.9, "serving": "1 cup", "serving_g": 67, "cup_g": 67},
    {"name": "Edamame", "kcal": 121, "protein": 11.9, "carbs": 8.9, "fat": 5.2, "serving": "1/2 cup", "serving_g": 78, "cup_g": 156},
    {"name": "Pickles", "kcal": 11, "protein": 0.3, "carbs": 2.3, "fat": 0.2, "serving": "1 spear", "serving_g": 35},
    {"name": "Olives", "kcal": 115, "protein": 0.8, "carbs": 6.3, "fat": 10.7, "serving": "5 olives", "serving_g": 20},
    # ---- more proteins ----
    {"name": "Bacon", "kcal": 541, "protein": 37.0, "carbs": 1.4, "fat": 41.8, "serving": "2 slices", "serving_g": 16},
    {"name": "Sausage, pork", "kcal": 301, "protein": 14.4, "carbs": 2.9, "fat": 25.8, "serving": "1 link", "serving_g": 75},
    {"name": "Ham, deli", "kcal": 145, "protein": 20.9, "carbs": 1.5, "fat": 5.5, "serving": "2 slices", "serving_g": 56},
    {"name": "Pepperoni", "kcal": 504, "protein": 19.3, "carbs": 4.1, "fat": 45.8, "serving": "1 oz", "serving_g": 28},
    {"name": "Salami", "kcal": 407, "protein": 22.6, "carbs": 1.6, "fat": 34.3, "serving": "1 oz", "serving_g": 28},
    {"name": "Meatballs", "kcal": 197, "protein": 15.3, "carbs": 8.1, "fat": 11.4, "serving": "3 meatballs", "serving_g": 85},
    {"name": "Steak, ribeye", "kcal": 291, "protein": 24.8, "carbs": 0.0, "fat": 20.7, "serving": "6 oz", "serving_g": 170},
    {"name": "Lamb chop", "kcal": 294, "protein": 24.5, "carbs": 0.0, "fat": 21.2, "serving": "1 chop", "serving_g": 90},
    {"name": "Cod", "kcal": 105, "protein": 23.0, "carbs": 0.0, "fat": 0.7, "serving": "1 fillet", "serving_g": 150},
    {"name": "Tilapia", "kcal": 128, "protein": 26.1, "carbs": 0.0, "fat": 2.7, "serving": "1 fillet", "serving_g": 130},
    {"name": "Crab cakes", "kcal": 194, "protein": 14.9, "carbs": 12.9, "fat": 9.9, "serving": "1 cake", "serving_g": 60},
    {"name": "Rotisserie chicken", "kcal": 159, "protein": 28.4, "carbs": 0.0, "fat": 4.1, "serving": "1 cup", "serving_g": 140, "cup_g": 140},
    {"name": "Turkey bacon", "kcal": 382, "protein": 29.4, "carbs": 3.3, "fat": 27.4, "serving": "2 slices", "serving_g": 16},
    {"name": "Prosciutto", "kcal": 278, "protein": 30.6, "carbs": 0.0, "fat": 16.4, "serving": "1 oz", "serving_g": 28},
    # ---- more dairy ----
    {"name": "String cheese", "kcal": 357, "protein": 25.0, "carbs": 2.5, "fat": 27.5, "serving": "1 stick", "serving_g": 28},
    {"name": "Cottage cheese", "kcal": 98, "protein": 11.1, "carbs": 3.4, "fat": 4.3, "serving": "1/2 cup", "serving_g": 113, "cup_g": 226},
    {"name": "Sour cream", "kcal": 198, "protein": 2.4, "carbs": 4.6, "fat": 19.4, "serving": "2 tbsp", "serving_g": 30},
    {"name": "Whipped cream", "kcal": 257, "protein": 2.9, "carbs": 12.5, "fat": 22.2, "serving": "2 tbsp", "serving_g": 15},
    {"name": "Ice cream, chocolate", "kcal": 216, "protein": 3.8, "carbs": 25.4, "fat": 11.2, "serving": "1/2 cup", "serving_g": 66, "cup_g": 132},
    {"name": "Frozen yogurt", "kcal": 127, "protein": 3.9, "carbs": 23.9, "fat": 2.4, "serving": "1/2 cup", "serving_g": 90, "cup_g": 180},
    # ---- frozen ----
    {"name": "Pizza rolls", "kcal": 297, "protein": 9.9, "carbs": 38.4, "fat": 11.4, "serving": "6 rolls", "serving_g": 85},
    {"name": "Hot pocket", "kcal": 285, "protein": 10.9, "carbs": 33.9, "fat": 11.9, "serving": "1 pocket", "serving_g": 127},
    {"name": "Ice cream sandwich", "kcal": 249, "protein": 4.4, "carbs": 38.9, "fat": 8.9, "serving": "1 sandwich", "serving_g": 70},
    # ---- Ben & Jerry's (label values, serving = 2/3 cup) ----
    {"name": "Ben & Jerry's Cherry Garcia", "kcal": 239, "protein": 3.8, "carbs": 26.0, "fat": 13.0, "serving": "2/3 cup", "serving_g": 140, "cup_g": 210},
    {"name": "Ben & Jerry's Chunky Monkey", "kcal": 277, "protein": 4.4, "carbs": 25.5, "fat": 16.8, "serving": "2/3 cup", "serving_g": 137, "cup_g": 206},
    {"name": "Ben & Jerry's Half Baked", "kcal": 265, "protein": 4.5, "carbs": 33.3, "fat": 12.9, "serving": "2/3 cup", "serving_g": 132, "cup_g": 198},
    {"name": "Ben & Jerry's Phish Food", "kcal": 277, "protein": 3.5, "carbs": 39.0, "fat": 12.0, "serving": "2/3 cup", "serving_g": 141, "cup_g": 212},
    {"name": "Ben & Jerry's Chocolate Fudge Brownie", "kcal": 250, "protein": 4.6, "carbs": 29.4, "fat": 12.2, "serving": "2/3 cup", "serving_g": 133, "cup_g": 200},
    {"name": "Ben & Jerry's Chocolate Chip Cookie Dough", "kcal": 261, "protein": 4.0, "carbs": 31.0, "fat": 13.5, "serving": "2/3 cup", "serving_g": 134, "cup_g": 201},
    {"name": "Ben & Jerry's The Tonight Dough", "kcal": 288, "protein": 4.5, "carbs": 35.0, "fat": 15.0, "serving": "2/3 cup", "serving_g": 139, "cup_g": 209},
    {"name": "Ben & Jerry's Americone Dream", "kcal": 270, "protein": 4.0, "carbs": 32.0, "fat": 14.0, "serving": "2/3 cup", "serving_g": 137, "cup_g": 206},
    {"name": "Ben & Jerry's Netflix & Chilll'd", "kcal": 273, "protein": 5.0, "carbs": 31.0, "fat": 15.0, "serving": "2/3 cup", "serving_g": 138, "cup_g": 207},
    {"name": "Ben & Jerry's Strawberry Cheesecake", "kcal": 247, "protein": 4.3, "carbs": 28.0, "fat": 13.0, "serving": "2/3 cup", "serving_g": 134, "cup_g": 201},
    {"name": "Ben & Jerry's New York Super Fudge Chunk", "kcal": 280, "protein": 4.5, "carbs": 29.0, "fat": 17.0, "serving": "2/3 cup", "serving_g": 136, "cup_g": 204},
    {"name": "Ben & Jerry's Coffee Coffee BuzzBuzzBuzz", "kcal": 241, "protein": 4.3, "carbs": 26.0, "fat": 13.5, "serving": "2/3 cup", "serving_g": 133, "cup_g": 200},
    {"name": "Ben & Jerry's Milk & Cookies", "kcal": 273, "protein": 4.3, "carbs": 31.0, "fat": 15.0, "serving": "2/3 cup", "serving_g": 132, "cup_g": 198},
    {"name": "Ben & Jerry's Peanut Butter Cup", "kcal": 281, "protein": 6.0, "carbs": 27.0, "fat": 17.0, "serving": "2/3 cup", "serving_g": 138, "cup_g": 207},
    {"name": "Popsicle", "kcal": 77, "protein": 0.0, "carbs": 19.4, "fat": 0.0, "serving": "1 pop", "serving_g": 65},
    {"name": "French toast", "kcal": 229, "protein": 6.8, "carbs": 37.3, "fat": 6.0, "serving": "1 slice", "serving_g": 65},
    {"name": "Breakfast sausage links", "kcal": 346, "protein": 18.0, "carbs": 2.0, "fat": 32.0, "serving": "2 links", "serving_g": 50},
    {"name": "Oatmeal, cooked", "kcal": 68, "protein": 2.5, "carbs": 12.0, "fat": 1.4, "serving": "1 cup", "serving_g": 234, "cup_g": 234},
    {"name": "Grits, cooked", "kcal": 71, "protein": 1.7, "carbs": 15.5, "fat": 0.5, "serving": "1 cup", "serving_g": 242, "cup_g": 242},
    {"name": "Breakfast burrito", "kcal": 206, "protein": 9.0, "carbs": 18.0, "fat": 11.0, "serving": "1 burrito", "serving_g": 150},
    {"name": "Ham, sliced", "kcal": 145, "protein": 20.9, "carbs": 1.5, "fat": 5.5, "serving": "2 slices", "serving_g": 56},
    {"name": "Chicken nuggets, breaded", "kcal": 296, "protein": 15.9, "carbs": 15.6, "fat": 18.5, "serving": "6 nuggets", "serving_g": 96},
    {"name": "Meatballs, beef", "kcal": 268, "protein": 15.9, "carbs": 7.7, "fat": 19.3, "serving": "4 meatballs", "serving_g": 100},
    {"name": "Steak, sirloin", "kcal": 183, "protein": 28.9, "carbs": 0.0, "fat": 7.1, "serving": "6 oz", "serving_g": 170},
    {"name": "Pork tenderloin", "kcal": 143, "protein": 26.2, "carbs": 0.0, "fat": 3.5, "serving": "4 oz", "serving_g": 113},
    {"name": "Lamb chops", "kcal": 294, "protein": 24.5, "carbs": 0.0, "fat": 21.1, "serving": "3 chops", "serving_g": 120},
    {"name": "Turkey sausage", "kcal": 196, "protein": 15.0, "carbs": 3.0, "fat": 13.0, "serving": "2 links", "serving_g": 60},
    {"name": "Kielbasa", "kcal": 333, "protein": 14.0, "carbs": 4.0, "fat": 30.0, "serving": "2 oz", "serving_g": 56},
    {"name": "Corn dog", "kcal": 330, "protein": 9.0, "carbs": 32.0, "fat": 18.0, "serving": "1 corn dog", "serving_g": 76},
    {"name": "Fish sticks", "kcal": 260, "protein": 12.0, "carbs": 20.0, "fat": 14.0, "serving": "4 sticks", "serving_g": 100},
    {"name": "Couscous, cooked", "kcal": 112, "protein": 3.8, "carbs": 23.2, "fat": 0.2, "serving": "1 cup", "serving_g": 157, "cup_g": 157},
    {"name": "Ramen noodles, cooked", "kcal": 140, "protein": 4.0, "carbs": 26.0, "fat": 5.0, "serving": "1 pack", "serving_g": 300},
    {"name": "Garlic bread", "kcal": 350, "protein": 7.0, "carbs": 45.0, "fat": 16.0, "serving": "1 slice", "serving_g": 40},
    {"name": "Dinner roll", "kcal": 310, "protein": 9.0, "carbs": 54.0, "fat": 8.0, "serving": "1 roll", "serving_g": 35},
    {"name": "Tortilla, flour 10in", "kcal": 310, "protein": 8.0, "carbs": 52.0, "fat": 8.0, "serving": "1 tortilla", "serving_g": 60},
    {"name": "Tortilla, corn", "kcal": 218, "protein": 5.7, "carbs": 44.6, "fat": 2.9, "serving": "1 tortilla", "serving_g": 24},
    {"name": "Pita", "kcal": 275, "protein": 9.0, "carbs": 56.0, "fat": 1.2, "serving": "1 pita", "serving_g": 60},
    {"name": "French fries", "kcal": 319, "protein": 3.4, "carbs": 41.1, "fat": 17.2, "serving": "medium", "serving_g": 117},
    {"name": "Coleslaw", "kcal": 153, "protein": 1.3, "carbs": 14.6, "fat": 10.0, "serving": "1/2 cup", "serving_g": 110, "cup_g": 220},
    {"name": "Mashed potatoes", "kcal": 83, "protein": 1.7, "carbs": 17.3, "fat": 1.0, "serving": "1/2 cup", "serving_g": 105, "cup_g": 210},
    {"name": "Baked beans", "kcal": 106, "protein": 5.0, "carbs": 24.0, "fat": 0.5, "serving": "1/2 cup", "serving_g": 130, "cup_g": 260},
    {"name": "Popcorn, buttered", "kcal": 500, "protein": 8.0, "carbs": 60.0, "fat": 28.0, "serving": "3 cups", "serving_g": 30, "cup_g": 10},
    {"name": "Pretzels, hard", "kcal": 380, "protein": 10.0, "carbs": 79.0, "fat": 3.0, "serving": "1 oz", "serving_g": 28},
    {"name": "Pita chips", "kcal": 430, "protein": 10.0, "carbs": 68.0, "fat": 14.0, "serving": "10 chips", "serving_g": 28},
    {"name": "Cheese puffs", "kcal": 532, "protein": 7.0, "carbs": 52.0, "fat": 32.0, "serving": "1 oz", "serving_g": 28},
    {"name": "Rice cakes", "kcal": 387, "protein": 8.2, "carbs": 81.5, "fat": 2.8, "serving": "1 cake", "serving_g": 9},
    {"name": "Graham crackers", "kcal": 430, "protein": 8.0, "carbs": 76.0, "fat": 10.0, "serving": "2 crackers", "serving_g": 28},
    {"name": "Saltine crackers", "kcal": 421, "protein": 9.5, "carbs": 74.3, "fat": 8.9, "serving": "5 crackers", "serving_g": 30},
    {"name": "Animal crackers", "kcal": 446, "protein": 7.0, "carbs": 74.0, "fat": 14.0, "serving": "12 crackers", "serving_g": 30},
    {"name": "Jelly beans", "kcal": 375, "protein": 0.0, "carbs": 94.0, "fat": 0.0, "serving": "25 beans", "serving_g": 40},
    {"name": "Candy corn", "kcal": 380, "protein": 0.0, "carbs": 92.0, "fat": 0.0, "serving": "20 pieces", "serving_g": 40},
    {"name": "Chocolate bar, milk", "kcal": 535, "protein": 7.7, "carbs": 59.4, "fat": 29.7, "serving": "1 bar", "serving_g": 44},
    {"name": "Dark chocolate", "kcal": 598, "protein": 7.8, "carbs": 45.9, "fat": 42.6, "serving": "1 oz", "serving_g": 28},
    {"name": "White chocolate", "kcal": 539, "protein": 5.9, "carbs": 59.2, "fat": 32.1, "serving": "1 oz", "serving_g": 28},
    {"name": "Lollipop", "kcal": 396, "protein": 0.0, "carbs": 98.0, "fat": 0.0, "serving": "1 pop", "serving_g": 17},
    {"name": "Caramel", "kcal": 382, "protein": 4.3, "carbs": 77.5, "fat": 8.1, "serving": "5 pieces", "serving_g": 40},
    {"name": "Ice cream, vanilla", "kcal": 207, "protein": 3.5, "carbs": 23.6, "fat": 11.0, "serving": "1/2 cup", "serving_g": 66, "cup_g": 132},
    {"name": "Milk, whole", "kcal": 61, "protein": 3.2, "carbs": 4.8, "fat": 3.3, "serving": "1 cup", "serving_g": 244, "cup_g": 244},
    {"name": "Milk, 2%", "kcal": 50, "protein": 3.3, "carbs": 4.8, "fat": 2.0, "serving": "1 cup", "serving_g": 244, "cup_g": 244},
    {"name": "Milk, skim", "kcal": 34, "protein": 3.4, "carbs": 5.0, "fat": 0.1, "serving": "1 cup", "serving_g": 244, "cup_g": 244},
    {"name": "Heavy cream", "kcal": 340, "protein": 2.8, "carbs": 2.8, "fat": 36.1, "serving": "1 tbsp", "serving_g": 15},
    {"name": "Half and half", "kcal": 123, "protein": 3.1, "carbs": 4.3, "fat": 11.7, "serving": "2 tbsp", "serving_g": 30},
    {"name": "Yogurt, flavored", "kcal": 85, "protein": 4.0, "carbs": 15.0, "fat": 2.0, "serving": "1 container", "serving_g": 170},
    {"name": "Milkshake, chocolate", "kcal": 112, "protein": 3.3, "carbs": 19.5, "fat": 2.7, "serving": "12 oz", "serving_g": 340},
    {"name": "Smoothie, fruit", "kcal": 70, "protein": 1.0, "carbs": 16.0, "fat": 0.5, "serving": "12 oz", "serving_g": 340},
    {"name": "Energy drink", "kcal": 45, "protein": 0.3, "carbs": 11.0, "fat": 0.0, "serving": "8 oz", "serving_g": 240},
    {"name": "Sports drink", "kcal": 26, "protein": 0.0, "carbs": 6.5, "fat": 0.0, "serving": "12 oz", "serving_g": 360},
    {"name": "Corn, sweet", "kcal": 86, "protein": 3.3, "carbs": 19.0, "fat": 1.4, "serving": "1 ear", "serving_g": 100},
    {"name": "Peas", "kcal": 81, "protein": 5.4, "carbs": 14.5, "fat": 0.4, "serving": "1/2 cup", "serving_g": 80, "cup_g": 160},
    {"name": "Sweet potato, baked", "kcal": 90, "protein": 2.0, "carbs": 20.7, "fat": 0.2, "serving": "1 medium", "serving_g": 130},
    {"name": "Chicken sandwich, crispy", "kcal": 250, "protein": 13.0, "carbs": 26.0, "fat": 10.0, "serving": "1 sandwich", "serving_g": 180},
    {"name": "Taco, beef", "kcal": 226, "protein": 11.0, "carbs": 17.0, "fat": 13.0, "serving": "1 taco", "serving_g": 100},
    {"name": "Pizza, pepperoni slice", "kcal": 298, "protein": 13.4, "carbs": 33.2, "fat": 12.4, "serving": "1 slice", "serving_g": 110},
    {"name": "Pizza, cheese slice", "kcal": 271, "protein": 11.7, "carbs": 33.8, "fat": 9.7, "serving": "1 slice", "serving_g": 100},
    {"name": "Ice cream sundae", "kcal": 200, "protein": 4.0, "carbs": 30.0, "fat": 8.0, "serving": "1 sundae", "serving_g": 150},
    {"name": "Churro", "kcal": 380, "protein": 4.0, "carbs": 60.0, "fat": 14.0, "serving": "1 churro", "serving_g": 45},
    {"name": "Eclair", "kcal": 320, "protein": 6.0, "carbs": 35.0, "fat": 17.0, "serving": "1 eclair", "serving_g": 85},
    {"name": "Rice pudding", "kcal": 130, "protein": 3.0, "carbs": 24.0, "fat": 2.0, "serving": "1/2 cup", "serving_g": 130, "cup_g": 260},
    {"name": "Pudding, chocolate", "kcal": 105, "protein": 2.5, "carbs": 20.0, "fat": 2.0, "serving": "1/2 cup", "serving_g": 130, "cup_g": 260},
    # ---- pasta (all shapes & dishes) ----
    {"name": "Spaghetti, cooked", "kcal": 158, "protein": 5.8, "carbs": 30.9, "fat": 0.9, "serving": "1 cup", "serving_g": 140, "cup_g": 140},
    {"name": "Penne, cooked", "kcal": 155, "protein": 5.8, "carbs": 30.0, "fat": 0.9, "serving": "1 cup", "serving_g": 140, "cup_g": 140},
    {"name": "Rotini, cooked", "kcal": 155, "protein": 5.8, "carbs": 30.0, "fat": 0.9, "serving": "1 cup", "serving_g": 107, "cup_g": 107},
    {"name": "Fettuccine, cooked", "kcal": 155, "protein": 5.5, "carbs": 30.5, "fat": 0.9, "serving": "1 cup", "serving_g": 140, "cup_g": 140},
    {"name": "Linguine, cooked", "kcal": 155, "protein": 5.8, "carbs": 30.0, "fat": 0.9, "serving": "1 cup", "serving_g": 140, "cup_g": 140},
    {"name": "Angel hair pasta, cooked", "kcal": 155, "protein": 5.8, "carbs": 30.0, "fat": 0.9, "serving": "1 cup", "serving_g": 140, "cup_g": 140},
    {"name": "Rigatoni, cooked", "kcal": 155, "protein": 5.8, "carbs": 30.0, "fat": 0.9, "serving": "1 cup", "serving_g": 140, "cup_g": 140},
    {"name": "Macaroni, cooked", "kcal": 131, "protein": 4.9, "carbs": 26.0, "fat": 0.7, "serving": "1 cup", "serving_g": 140, "cup_g": 140},
    {"name": "Whole wheat pasta, cooked", "kcal": 145, "protein": 6.0, "carbs": 29.0, "fat": 0.8, "serving": "1 cup", "serving_g": 140, "cup_g": 140},
    {"name": "Egg noodles, cooked", "kcal": 146, "protein": 5.6, "carbs": 25.0, "fat": 2.4, "serving": "1 cup", "serving_g": 160, "cup_g": 160},
    {"name": "Buttered noodles", "kcal": 200, "protein": 5.0, "carbs": 28.0, "fat": 7.5, "serving": "1 cup", "serving_g": 150, "cup_g": 150},
    {"name": "Pasta with marinara", "kcal": 125, "protein": 4.0, "carbs": 22.0, "fat": 2.2, "serving": "1 cup", "serving_g": 240, "cup_g": 240},
    {"name": "Pasta with meat sauce", "kcal": 150, "protein": 6.5, "carbs": 20.0, "fat": 4.8, "serving": "1 cup", "serving_g": 250, "cup_g": 250},
    {"name": "Fettuccine alfredo", "kcal": 220, "protein": 7.0, "carbs": 22.0, "fat": 11.5, "serving": "1 cup", "serving_g": 240, "cup_g": 240},
    {"name": "Chicken alfredo pasta", "kcal": 215, "protein": 11.0, "carbs": 20.0, "fat": 10.0, "serving": "1 cup", "serving_g": 240, "cup_g": 240},
    {"name": "Pasta carbonara", "kcal": 235, "protein": 8.5, "carbs": 22.0, "fat": 12.0, "serving": "1 cup", "serving_g": 240, "cup_g": 240},
    {"name": "Pesto pasta", "kcal": 230, "protein": 6.5, "carbs": 24.0, "fat": 12.0, "serving": "1 cup", "serving_g": 220, "cup_g": 220},
    {"name": "Penne alla vodka", "kcal": 175, "protein": 5.5, "carbs": 22.0, "fat": 7.0, "serving": "1 cup", "serving_g": 240, "cup_g": 240},
    {"name": "Garlic butter pasta", "kcal": 215, "protein": 5.0, "carbs": 27.0, "fat": 9.5, "serving": "1 cup", "serving_g": 150, "cup_g": 150},
    {"name": "Shrimp scampi pasta", "kcal": 185, "protein": 9.0, "carbs": 21.0, "fat": 7.0, "serving": "1 cup", "serving_g": 230, "cup_g": 230},
    {"name": "Baked ziti", "kcal": 160, "protein": 7.5, "carbs": 19.0, "fat": 6.0, "serving": "1 cup", "serving_g": 240, "cup_g": 240},
    {"name": "Stuffed shells", "kcal": 155, "protein": 7.0, "carbs": 18.0, "fat": 6.0, "serving": "2 shells", "serving_g": 110},
    {"name": "Cheese ravioli", "kcal": 190, "protein": 7.5, "carbs": 26.0, "fat": 6.0, "serving": "1 cup", "serving_g": 130, "cup_g": 130},
    {"name": "Meat ravioli", "kcal": 210, "protein": 9.0, "carbs": 25.0, "fat": 8.0, "serving": "1 cup", "serving_g": 130, "cup_g": 130},
    {"name": "Cheese tortellini", "kcal": 200, "protein": 8.0, "carbs": 27.0, "fat": 6.5, "serving": "1 cup", "serving_g": 115, "cup_g": 115},
    {"name": "Gnocchi", "kcal": 175, "protein": 4.5, "carbs": 34.0, "fat": 2.0, "serving": "1 cup", "serving_g": 160, "cup_g": 160},
    {"name": "Orzo, cooked", "kcal": 150, "protein": 5.5, "carbs": 29.0, "fat": 1.0, "serving": "1 cup", "serving_g": 170, "cup_g": 170},
    {"name": "Pasta salad", "kcal": 150, "protein": 4.0, "carbs": 19.0, "fat": 6.5, "serving": "1 cup", "serving_g": 180, "cup_g": 180},
    {"name": "Mac and cheese, Kraft", "kcal": 164, "protein": 5.5, "carbs": 23.0, "fat": 5.5, "serving": "1 cup", "serving_g": 200, "cup_g": 200},
    {"name": "Rice noodles, cooked", "kcal": 130, "protein": 2.0, "carbs": 29.0, "fat": 0.4, "serving": "1 cup", "serving_g": 176, "cup_g": 176},
    {"name": "Udon noodles, cooked", "kcal": 115, "protein": 3.5, "carbs": 23.5, "fat": 0.4, "serving": "1 cup", "serving_g": 170, "cup_g": 170},
    {"name": "Soba noodles, cooked", "kcal": 99, "protein": 5.1, "carbs": 21.4, "fat": 0.1, "serving": "1 cup", "serving_g": 114, "cup_g": 114},
    {"name": "Chow mein", "kcal": 200, "protein": 5.0, "carbs": 24.0, "fat": 9.0, "serving": "1 cup", "serving_g": 180, "cup_g": 180},
    # ---- breakfast round 2 ----
    {"name": "Pop-Tarts, frosted strawberry", "kcal": 370, "protein": 3.5, "carbs": 69.0, "fat": 9.0, "serving": "1 pastry", "serving_g": 52},
    {"name": "Pop-Tarts, brown sugar cinnamon", "kcal": 410, "protein": 4.0, "carbs": 66.0, "fat": 14.5, "serving": "1 pastry", "serving_g": 52},
    {"name": "Bacon egg & cheese sandwich", "kcal": 240, "protein": 11.0, "carbs": 20.0, "fat": 13.0, "serving": "1 sandwich", "serving_g": 150},
    {"name": "Egg & cheese sandwich", "kcal": 220, "protein": 10.0, "carbs": 22.0, "fat": 10.0, "serving": "1 sandwich", "serving_g": 130},
    {"name": "Sausage patty", "kcal": 340, "protein": 16.0, "carbs": 1.0, "fat": 30.0, "serving": "1 patty", "serving_g": 45},
    {"name": "Canadian bacon", "kcal": 110, "protein": 18.0, "carbs": 2.0, "fat": 3.0, "serving": "2 slices", "serving_g": 47},
    {"name": "Home fries", "kcal": 120, "protein": 1.8, "carbs": 18.0, "fat": 4.5, "serving": "1 cup", "serving_g": 150, "cup_g": 150},
    {"name": "Corned beef hash", "kcal": 180, "protein": 9.0, "carbs": 10.0, "fat": 11.5, "serving": "1 cup", "serving_g": 236, "cup_g": 236},
    {"name": "Avocado toast", "kcal": 190, "protein": 5.0, "carbs": 20.0, "fat": 10.5, "serving": "1 slice", "serving_g": 130},
    {"name": "Acai bowl", "kcal": 110, "protein": 2.5, "carbs": 20.0, "fat": 2.5, "serving": "1 bowl", "serving_g": 250},
    {"name": "Clif Bar", "kcal": 350, "protein": 14.0, "carbs": 45.0, "fat": 7.0, "serving": "1 bar", "serving_g": 68},
    {"name": "Protein bar", "kcal": 300, "protein": 30.0, "carbs": 30.0, "fat": 8.0, "serving": "1 bar", "serving_g": 60},
    # ---- proteins round 2 ----
    {"name": "Ground turkey 93%", "kcal": 170, "protein": 21.0, "carbs": 0.0, "fat": 9.5, "serving": "4 oz", "serving_g": 113},
    {"name": "Filet mignon", "kcal": 230, "protein": 27.0, "carbs": 0.0, "fat": 13.0, "serving": "1 steak", "serving_g": 150},
    {"name": "NY strip steak", "kcal": 240, "protein": 26.0, "carbs": 0.0, "fat": 14.5, "serving": "1 steak", "serving_g": 170},
    {"name": "Pork ribs, BBQ", "kcal": 290, "protein": 22.0, "carbs": 8.0, "fat": 19.0, "serving": "3 ribs", "serving_g": 160},
    {"name": "Pulled pork", "kcal": 250, "protein": 23.0, "carbs": 0.0, "fat": 17.0, "serving": "4 oz", "serving_g": 113},
    {"name": "Chicken drumstick", "kcal": 215, "protein": 26.0, "carbs": 0.0, "fat": 11.5, "serving": "1 drumstick", "serving_g": 100},
    {"name": "Meatloaf", "kcal": 230, "protein": 13.0, "carbs": 9.0, "fat": 15.5, "serving": "1 slice", "serving_g": 110},
    {"name": "Turkey, deli sliced", "kcal": 105, "protein": 17.5, "carbs": 3.0, "fat": 2.2, "serving": "2 slices", "serving_g": 56},
    {"name": "Roast beef, deli", "kcal": 145, "protein": 24.0, "carbs": 1.0, "fat": 5.0, "serving": "2 slices", "serving_g": 56},
    {"name": "Bologna", "kcal": 300, "protein": 11.0, "carbs": 5.0, "fat": 26.0, "serving": "1 slice", "serving_g": 28},
    {"name": "Fish and chips", "kcal": 270, "protein": 11.0, "carbs": 24.0, "fat": 14.5, "serving": "1 serving", "serving_g": 250},
    {"name": "Popcorn shrimp", "kcal": 300, "protein": 11.0, "carbs": 22.0, "fat": 18.5, "serving": "1 cup", "serving_g": 100, "cup_g": 100},
    {"name": "Lobster", "kcal": 89, "protein": 19.0, "carbs": 0.0, "fat": 0.9, "serving": "1 tail", "serving_g": 125},
    {"name": "Scallops", "kcal": 105, "protein": 20.0, "carbs": 3.0, "fat": 1.0, "serving": "6 scallops", "serving_g": 120},
    {"name": "Sardines", "kcal": 208, "protein": 24.6, "carbs": 0.0, "fat": 11.4, "serving": "1 can", "serving_g": 92},
    {"name": "Spam", "kcal": 315, "protein": 13.0, "carbs": 3.0, "fat": 28.0, "serving": "2 slices", "serving_g": 56},
    # ---- grains & sides round 2 ----
    {"name": "Scalloped potatoes", "kcal": 130, "protein": 3.0, "carbs": 15.0, "fat": 6.5, "serving": "1/2 cup", "serving_g": 120, "cup_g": 240},
    {"name": "Potato salad", "kcal": 145, "protein": 1.6, "carbs": 16.5, "fat": 8.3, "serving": "1/2 cup", "serving_g": 125, "cup_g": 250},
    {"name": "Stuffing", "kcal": 195, "protein": 3.5, "carbs": 22.0, "fat": 10.0, "serving": "1/2 cup", "serving_g": 100, "cup_g": 200},
    {"name": "Macaroni salad", "kcal": 190, "protein": 3.0, "carbs": 21.0, "fat": 10.5, "serving": "1/2 cup", "serving_g": 120, "cup_g": 240},
    {"name": "Hawaiian roll", "kcal": 300, "protein": 7.0, "carbs": 48.0, "fat": 8.0, "serving": "1 roll", "serving_g": 28},
    {"name": "Sourdough bread", "kcal": 260, "protein": 9.0, "carbs": 50.0, "fat": 2.0, "serving": "1 slice", "serving_g": 45},
    {"name": "Rye bread", "kcal": 259, "protein": 8.5, "carbs": 48.0, "fat": 3.3, "serving": "1 slice", "serving_g": 32},
    {"name": "Sticky rice", "kcal": 150, "protein": 3.0, "carbs": 33.0, "fat": 0.5, "serving": "1 cup", "serving_g": 160, "cup_g": 160},
    {"name": "Spanish rice", "kcal": 140, "protein": 3.0, "carbs": 25.0, "fat": 3.0, "serving": "1 cup", "serving_g": 165, "cup_g": 165},
    {"name": "Refried beans", "kcal": 135, "protein": 8.0, "carbs": 20.0, "fat": 2.5, "serving": "1/2 cup", "serving_g": 120, "cup_g": 240},
    {"name": "Hush puppies", "kcal": 330, "protein": 5.0, "carbs": 40.0, "fat": 17.0, "serving": "3 pieces", "serving_g": 60},
    {"name": "Barley, cooked", "kcal": 123, "protein": 2.3, "carbs": 28.2, "fat": 0.4, "serving": "1 cup", "serving_g": 157, "cup_g": 157},
    {"name": "Farro, cooked", "kcal": 150, "protein": 5.5, "carbs": 30.0, "fat": 1.0, "serving": "1 cup", "serving_g": 170, "cup_g": 170},
    {"name": "Wild rice, cooked", "kcal": 101, "protein": 4.0, "carbs": 21.3, "fat": 0.3, "serving": "1 cup", "serving_g": 164, "cup_g": 164},
    # ---- mexican round 2 ----
    {"name": "Burrito, chicken", "kcal": 210, "protein": 11.0, "carbs": 25.0, "fat": 7.0, "serving": "1 burrito", "serving_g": 260},
    {"name": "Burrito, beef", "kcal": 230, "protein": 11.0, "carbs": 24.0, "fat": 10.0, "serving": "1 burrito", "serving_g": 260},
    {"name": "Burrito, steak", "kcal": 215, "protein": 12.0, "carbs": 24.0, "fat": 8.0, "serving": "1 burrito", "serving_g": 260},
    {"name": "Enchilada, chicken", "kcal": 165, "protein": 9.0, "carbs": 15.0, "fat": 7.5, "serving": "1 enchilada", "serving_g": 130},
    {"name": "Enchilada, cheese", "kcal": 180, "protein": 8.0, "carbs": 14.0, "fat": 10.0, "serving": "1 enchilada", "serving_g": 120},
    {"name": "Chimichanga", "kcal": 285, "protein": 11.0, "carbs": 30.0, "fat": 13.5, "serving": "1 chimichanga", "serving_g": 175},
    {"name": "Tamale", "kcal": 210, "protein": 6.0, "carbs": 22.0, "fat": 11.0, "serving": "1 tamale", "serving_g": 130},
    {"name": "Chili con carne", "kcal": 130, "protein": 9.5, "carbs": 10.0, "fat": 6.0, "serving": "1 cup", "serving_g": 250, "cup_g": 250},
    {"name": "Elote, street corn", "kcal": 180, "protein": 5.0, "carbs": 20.0, "fat": 9.5, "serving": "1 ear", "serving_g": 130},
    {"name": "Quesadilla, chicken", "kcal": 270, "protein": 15.0, "carbs": 24.0, "fat": 12.5, "serving": "1 quesadilla", "serving_g": 180},
    {"name": "Fajitas, chicken", "kcal": 130, "protein": 12.0, "carbs": 7.0, "fat": 6.0, "serving": "1 cup", "serving_g": 200, "cup_g": 200},
    {"name": "Empanada", "kcal": 290, "protein": 8.0, "carbs": 30.0, "fat": 15.0, "serving": "1 empanada", "serving_g": 90},
    {"name": "Plantains, fried", "kcal": 215, "protein": 1.5, "carbs": 45.0, "fat": 3.5, "serving": "1/2 cup", "serving_g": 85, "cup_g": 170},
    # ---- asian round 2 ----
    {"name": "Egg roll", "kcal": 220, "protein": 7.0, "carbs": 24.0, "fat": 10.5, "serving": "1 roll", "serving_g": 85},
    {"name": "Spring roll, fried", "kcal": 220, "protein": 5.0, "carbs": 24.0, "fat": 11.5, "serving": "1 roll", "serving_g": 60},
    {"name": "Potstickers, pork", "kcal": 230, "protein": 9.0, "carbs": 25.0, "fat": 10.0, "serving": "4 pieces", "serving_g": 120},
    {"name": "Dumplings, steamed", "kcal": 180, "protein": 8.0, "carbs": 24.0, "fat": 5.5, "serving": "4 pieces", "serving_g": 120},
    {"name": "Wonton soup", "kcal": 70, "protein": 4.0, "carbs": 8.0, "fat": 2.5, "serving": "1 cup", "serving_g": 240, "cup_g": 240},
    {"name": "Miso soup", "kcal": 35, "protein": 2.5, "carbs": 3.5, "fat": 1.2, "serving": "1 cup", "serving_g": 240, "cup_g": 240},
    {"name": "Beef and broccoli", "kcal": 130, "protein": 9.0, "carbs": 8.0, "fat": 7.0, "serving": "1 cup", "serving_g": 200, "cup_g": 200},
    {"name": "Sweet and sour chicken", "kcal": 240, "protein": 9.0, "carbs": 28.0, "fat": 10.5, "serving": "1 cup", "serving_g": 200, "cup_g": 200},
    {"name": "Kung pao chicken", "kcal": 180, "protein": 12.0, "carbs": 10.0, "fat": 10.5, "serving": "1 cup", "serving_g": 200, "cup_g": 200},
    {"name": "Teriyaki chicken", "kcal": 150, "protein": 16.0, "carbs": 9.0, "fat": 5.5, "serving": "1 cup", "serving_g": 180, "cup_g": 180},
    {"name": "Chicken katsu", "kcal": 260, "protein": 17.0, "carbs": 14.0, "fat": 15.0, "serving": "1 cutlet", "serving_g": 150},
    {"name": "Tempura shrimp", "kcal": 240, "protein": 11.0, "carbs": 18.0, "fat": 13.5, "serving": "4 pieces", "serving_g": 100},
    {"name": "Sushi, California roll", "kcal": 140, "protein": 4.0, "carbs": 24.0, "fat": 3.0, "serving": "8 pieces", "serving_g": 180},
    {"name": "Sushi, spicy tuna roll", "kcal": 160, "protein": 8.0, "carbs": 22.0, "fat": 4.5, "serving": "8 pieces", "serving_g": 180},
    {"name": "Nigiri, salmon", "kcal": 150, "protein": 8.0, "carbs": 21.0, "fat": 3.5, "serving": "2 pieces", "serving_g": 60},
    {"name": "Bibimbap", "kcal": 140, "protein": 6.0, "carbs": 19.0, "fat": 4.5, "serving": "1 bowl", "serving_g": 400},
    {"name": "Kimchi", "kcal": 15, "protein": 1.0, "carbs": 2.4, "fat": 0.5, "serving": "1/2 cup", "serving_g": 75, "cup_g": 150},
    {"name": "Pho", "kcal": 60, "protein": 4.0, "carbs": 8.0, "fat": 1.3, "serving": "1 cup", "serving_g": 240, "cup_g": 240},
    {"name": "Thai green curry", "kcal": 145, "protein": 6.0, "carbs": 7.0, "fat": 10.5, "serving": "1 cup", "serving_g": 240, "cup_g": 240},
    # ---- sandwiches round 2 ----
    {"name": "Sub, Italian", "kcal": 250, "protein": 12.0, "carbs": 24.0, "fat": 11.5, "serving": "6 inch", "serving_g": 230},
    {"name": "Sub, meatball", "kcal": 260, "protein": 13.0, "carbs": 26.0, "fat": 11.5, "serving": "6 inch", "serving_g": 250},
    {"name": "Philly cheesesteak", "kcal": 245, "protein": 15.0, "carbs": 22.0, "fat": 10.5, "serving": "1 sandwich", "serving_g": 260},
    {"name": "Reuben sandwich", "kcal": 290, "protein": 13.0, "carbs": 22.0, "fat": 16.5, "serving": "1 sandwich", "serving_g": 220},
    {"name": "French dip sandwich", "kcal": 230, "protein": 14.0, "carbs": 24.0, "fat": 8.5, "serving": "1 sandwich", "serving_g": 250},
    {"name": "Chicken salad sandwich", "kcal": 250, "protein": 11.0, "carbs": 22.0, "fat": 13.0, "serving": "1 sandwich", "serving_g": 170},
    {"name": "Tuna salad sandwich", "kcal": 240, "protein": 12.0, "carbs": 23.0, "fat": 11.0, "serving": "1 sandwich", "serving_g": 170},
    {"name": "Egg salad sandwich", "kcal": 260, "protein": 9.0, "carbs": 24.0, "fat": 14.0, "serving": "1 sandwich", "serving_g": 150},
    {"name": "Pulled pork sandwich", "kcal": 260, "protein": 14.0, "carbs": 28.0, "fat": 10.5, "serving": "1 sandwich", "serving_g": 200},
    {"name": "Sloppy joe", "kcal": 235, "protein": 11.0, "carbs": 24.0, "fat": 10.5, "serving": "1 sandwich", "serving_g": 190},
    {"name": "Grilled chicken sandwich", "kcal": 230, "protein": 15.0, "carbs": 24.0, "fat": 8.0, "serving": "1 sandwich", "serving_g": 190},
    {"name": "Wrap, chicken caesar", "kcal": 230, "protein": 12.0, "carbs": 22.0, "fat": 10.5, "serving": "1 wrap", "serving_g": 210},
    # ---- soups ----
    {"name": "Tomato soup", "kcal": 70, "protein": 1.5, "carbs": 13.0, "fat": 1.5, "serving": "1 cup", "serving_g": 245, "cup_g": 245},
    {"name": "Broccoli cheddar soup", "kcal": 130, "protein": 5.0, "carbs": 10.0, "fat": 8.0, "serving": "1 cup", "serving_g": 245, "cup_g": 245},
    {"name": "Clam chowder", "kcal": 120, "protein": 5.0, "carbs": 12.0, "fat": 5.5, "serving": "1 cup", "serving_g": 245, "cup_g": 245},
    {"name": "Minestrone", "kcal": 65, "protein": 3.0, "carbs": 10.0, "fat": 1.8, "serving": "1 cup", "serving_g": 240, "cup_g": 240},
    {"name": "French onion soup", "kcal": 90, "protein": 4.0, "carbs": 9.0, "fat": 4.5, "serving": "1 cup", "serving_g": 240, "cup_g": 240},
    {"name": "Potato soup", "kcal": 130, "protein": 4.0, "carbs": 15.0, "fat": 6.0, "serving": "1 cup", "serving_g": 245, "cup_g": 245},
    {"name": "Chicken noodle soup", "kcal": 60, "protein": 4.5, "carbs": 6.5, "fat": 1.8, "serving": "1 cup", "serving_g": 245, "cup_g": 245},
    {"name": "Chicken tortilla soup", "kcal": 90, "protein": 6.0, "carbs": 9.0, "fat": 3.5, "serving": "1 cup", "serving_g": 245, "cup_g": 245},
    {"name": "Beef stew", "kcal": 110, "protein": 8.0, "carbs": 9.0, "fat": 4.5, "serving": "1 cup", "serving_g": 250, "cup_g": 250},
    {"name": "Corn chowder", "kcal": 125, "protein": 3.5, "carbs": 16.0, "fat": 5.5, "serving": "1 cup", "serving_g": 245, "cup_g": 245},
    # ---- salads ----
    {"name": "Caesar salad", "kcal": 160, "protein": 5.0, "carbs": 7.0, "fat": 12.5, "serving": "1 cup", "serving_g": 120, "cup_g": 120},
    {"name": "Cobb salad", "kcal": 150, "protein": 10.0, "carbs": 4.5, "fat": 10.5, "serving": "1 cup", "serving_g": 150, "cup_g": 150},
    {"name": "Greek salad", "kcal": 110, "protein": 3.0, "carbs": 5.0, "fat": 9.0, "serving": "1 cup", "serving_g": 140, "cup_g": 140},
    {"name": "Garden salad", "kcal": 40, "protein": 2.0, "carbs": 6.0, "fat": 1.0, "serving": "1 cup", "serving_g": 110, "cup_g": 110},
    {"name": "Fruit salad", "kcal": 60, "protein": 0.8, "carbs": 15.0, "fat": 0.3, "serving": "1 cup", "serving_g": 150, "cup_g": 150},
    {"name": "Taco salad", "kcal": 210, "protein": 10.0, "carbs": 14.0, "fat": 13.0, "serving": "1 bowl", "serving_g": 300},
    # ---- fast food round 2 ----
    {"name": "McChicken", "kcal": 272, "protein": 9.5, "carbs": 26.5, "fat": 14.3, "serving": "1 sandwich", "serving_g": 147},
    {"name": "Filet-O-Fish", "kcal": 260, "protein": 10.7, "carbs": 25.3, "fat": 12.7, "serving": "1 sandwich", "serving_g": 150},
    {"name": "McFlurry, Oreo", "kcal": 179, "protein": 3.5, "carbs": 27.0, "fat": 6.3, "serving": "1 regular", "serving_g": 285},
    {"name": "Wendy's Frosty", "kcal": 120, "protein": 3.3, "carbs": 20.0, "fat": 2.9, "serving": "1 small", "serving_g": 283},
    {"name": "Chick-fil-A chicken sandwich", "kcal": 242, "protein": 15.4, "carbs": 22.5, "fat": 10.4, "serving": "1 sandwich", "serving_g": 182},
    {"name": "Chick-fil-A nuggets", "kcal": 230, "protein": 24.8, "carbs": 9.7, "fat": 10.6, "serving": "8 nuggets", "serving_g": 113},
    {"name": "Taco Bell burrito supreme", "kcal": 161, "protein": 6.9, "carbs": 20.6, "fat": 5.8, "serving": "1 burrito", "serving_g": 248},
    {"name": "Crunchwrap Supreme", "kcal": 216, "protein": 6.5, "carbs": 29.4, "fat": 8.2, "serving": "1 wrap", "serving_g": 245},
    {"name": "In-N-Out Double-Double", "kcal": 211, "protein": 11.7, "carbs": 12.3, "fat": 12.6, "serving": "1 burger", "serving_g": 317},
    {"name": "Popeyes chicken sandwich", "kcal": 241, "protein": 11.7, "carbs": 21.6, "fat": 11.7, "serving": "1 sandwich", "serving_g": 291},
    {"name": "Arby's roast beef sandwich", "kcal": 234, "protein": 14.9, "carbs": 24.7, "fat": 8.4, "serving": "1 sandwich", "serving_g": 154},
    {"name": "Dairy Queen Blizzard", "kcal": 188, "protein": 3.3, "carbs": 29.0, "fat": 7.0, "serving": "1 small", "serving_g": 255},
    # ---- snacks & candy round 2 ----
    {"name": "Cheetos Crunchy", "kcal": 536, "protein": 5.4, "carbs": 53.0, "fat": 32.0, "serving": "1 oz", "serving_g": 28},
    {"name": "Fritos", "kcal": 536, "protein": 5.4, "carbs": 57.0, "fat": 32.0, "serving": "1 oz", "serving_g": 28},
    {"name": "Doritos, Cool Ranch", "kcal": 500, "protein": 6.5, "carbs": 61.0, "fat": 25.0, "serving": "1 oz", "serving_g": 28},
    {"name": "SunChips", "kcal": 464, "protein": 7.0, "carbs": 68.0, "fat": 18.0, "serving": "1 oz", "serving_g": 28},
    {"name": "Veggie Straws", "kcal": 464, "protein": 3.6, "carbs": 61.0, "fat": 25.0, "serving": "1 oz", "serving_g": 28},
    {"name": "SkinnyPop popcorn", "kcal": 536, "protein": 7.0, "carbs": 57.0, "fat": 32.0, "serving": "1 oz", "serving_g": 28},
    {"name": "Beef jerky", "kcal": 410, "protein": 33.0, "carbs": 11.0, "fat": 26.0, "serving": "1 oz", "serving_g": 28},
    {"name": "Slim Jim", "kcal": 500, "protein": 18.0, "carbs": 7.0, "fat": 43.0, "serving": "1 stick", "serving_g": 28},
    {"name": "Chex Mix", "kcal": 429, "protein": 7.0, "carbs": 68.0, "fat": 14.0, "serving": "1/2 cup", "serving_g": 30, "cup_g": 60},
    {"name": "Swedish Fish", "kcal": 355, "protein": 0.0, "carbs": 88.0, "fat": 0.0, "serving": "12 pieces", "serving_g": 30},
    {"name": "Nerds", "kcal": 400, "protein": 0.0, "carbs": 93.0, "fat": 0.0, "serving": "1 tbsp", "serving_g": 15},
    {"name": "Airheads", "kcal": 393, "protein": 0.0, "carbs": 89.0, "fat": 2.0, "serving": "1 bar", "serving_g": 16},
    {"name": "Twizzlers", "kcal": 357, "protein": 1.5, "carbs": 83.0, "fat": 1.2, "serving": "4 pieces", "serving_g": 40},
    {"name": "Jolly Ranchers", "kcal": 389, "protein": 0.0, "carbs": 97.0, "fat": 0.0, "serving": "3 pieces", "serving_g": 18},
    {"name": "York Peppermint Pattie", "kcal": 367, "protein": 1.5, "carbs": 81.0, "fat": 6.7, "serving": "1 patty", "serving_g": 39},
    {"name": "Junior Mints", "kcal": 400, "protein": 1.7, "carbs": 84.0, "fat": 6.7, "serving": "16 pieces", "serving_g": 30},
    {"name": "M&M's, peanut", "kcal": 515, "protein": 9.5, "carbs": 59.0, "fat": 26.5, "serving": "1 pack", "serving_g": 47},
    {"name": "Reese's Pieces", "kcal": 500, "protein": 11.0, "carbs": 58.0, "fat": 24.0, "serving": "1 pack", "serving_g": 43},
    {"name": "Butterfinger", "kcal": 450, "protein": 5.0, "carbs": 70.0, "fat": 18.0, "serving": "1 bar", "serving_g": 55},
    {"name": "Milky Way", "kcal": 436, "protein": 3.5, "carbs": 71.0, "fat": 17.0, "serving": "1 bar", "serving_g": 52},
    {"name": "3 Musketeers", "kcal": 436, "protein": 2.5, "carbs": 76.0, "fat": 13.5, "serving": "1 bar", "serving_g": 54},
    {"name": "Almond Joy", "kcal": 479, "protein": 4.0, "carbs": 57.0, "fat": 25.0, "serving": "1 bar", "serving_g": 45},
    {"name": "Hershey's Cookies 'n' Creme", "kcal": 500, "protein": 6.0, "carbs": 60.0, "fat": 26.5, "serving": "1 bar", "serving_g": 43},
    {"name": "Crunch bar", "kcal": 474, "protein": 4.5, "carbs": 63.0, "fat": 22.0, "serving": "1 bar", "serving_g": 44},
    {"name": "Baby Ruth", "kcal": 440, "protein": 5.5, "carbs": 66.0, "fat": 19.0, "serving": "1 bar", "serving_g": 54},
    # ---- drinks round 2 ----
    {"name": "Mountain Dew", "kcal": 46, "protein": 0.0, "carbs": 12.4, "fat": 0.0, "serving": "12 oz", "serving_g": 355},
    {"name": "Fanta, orange", "kcal": 45, "protein": 0.0, "carbs": 12.2, "fat": 0.0, "serving": "12 oz", "serving_g": 355},
    {"name": "Root beer", "kcal": 42, "protein": 0.0, "carbs": 11.3, "fat": 0.0, "serving": "12 oz", "serving_g": 355},
    {"name": "Cream soda", "kcal": 45, "protein": 0.0, "carbs": 12.0, "fat": 0.0, "serving": "12 oz", "serving_g": 355},
    {"name": "Ginger ale", "kcal": 36, "protein": 0.0, "carbs": 9.2, "fat": 0.0, "serving": "12 oz", "serving_g": 355},
    {"name": "Diet Coke", "kcal": 0, "protein": 0.0, "carbs": 0.1, "fat": 0.0, "serving": "12 oz", "serving_g": 355},
    {"name": "Coke Zero", "kcal": 0, "protein": 0.0, "carbs": 0.0, "fat": 0.0, "serving": "12 oz", "serving_g": 355},
    {"name": "Vitamin Water", "kcal": 21, "protein": 0.0, "carbs": 5.5, "fat": 0.0, "serving": "20 oz", "serving_g": 591},
    {"name": "Arizona iced tea", "kcal": 38, "protein": 0.0, "carbs": 9.6, "fat": 0.0, "serving": "16 oz", "serving_g": 473},
    {"name": "Capri Sun", "kcal": 35, "protein": 0.0, "carbs": 9.0, "fat": 0.0, "serving": "1 pouch", "serving_g": 177},
    {"name": "SunnyD", "kcal": 25, "protein": 0.4, "carbs": 6.0, "fat": 0.0, "serving": "8 oz", "serving_g": 240},
    {"name": "BodyArmor", "kcal": 26, "protein": 0.0, "carbs": 6.3, "fat": 0.0, "serving": "16 oz", "serving_g": 473},
    {"name": "Prime Hydration", "kcal": 5, "protein": 0.0, "carbs": 1.2, "fat": 0.0, "serving": "1 bottle", "serving_g": 500},
    {"name": "Frappuccino, bottled", "kcal": 62, "protein": 2.3, "carbs": 11.0, "fat": 1.2, "serving": "1 bottle", "serving_g": 405},
    {"name": "Mocha", "kcal": 65, "protein": 3.0, "carbs": 10.0, "fat": 1.8, "serving": "12 oz", "serving_g": 355},
    {"name": "Cappuccino", "kcal": 40, "protein": 2.7, "carbs": 4.5, "fat": 1.2, "serving": "12 oz", "serving_g": 355},
    {"name": "Tea, hot", "kcal": 1, "protein": 0.0, "carbs": 0.3, "fat": 0.0, "serving": "8 oz", "serving_g": 240},
    {"name": "Bubble tea", "kcal": 80, "protein": 1.2, "carbs": 15.0, "fat": 1.8, "serving": "16 oz", "serving_g": 473},
    {"name": "Horchata", "kcal": 85, "protein": 1.5, "carbs": 15.0, "fat": 2.2, "serving": "12 oz", "serving_g": 355},
    {"name": "Eggnog", "kcal": 133, "protein": 4.6, "carbs": 20.0, "fat": 4.0, "serving": "1/2 cup", "serving_g": 125, "cup_g": 250},
    {"name": "Sparkling water", "kcal": 0, "protein": 0.0, "carbs": 0.0, "fat": 0.0, "serving": "12 oz", "serving_g": 355},
    # ---- cheese & dairy round 2 ----
    {"name": "Feta cheese", "kcal": 264, "protein": 14.2, "carbs": 4.1, "fat": 21.3, "serving": "1 oz", "serving_g": 28},
    {"name": "Swiss cheese", "kcal": 380, "protein": 27.0, "carbs": 5.4, "fat": 28.0, "serving": "1 slice", "serving_g": 28},
    {"name": "Provolone cheese", "kcal": 351, "protein": 25.6, "carbs": 2.1, "fat": 26.6, "serving": "1 slice", "serving_g": 28},
    {"name": "Pepper jack cheese", "kcal": 370, "protein": 23.0, "carbs": 1.7, "fat": 30.0, "serving": "1 slice", "serving_g": 28},
    {"name": "Gouda cheese", "kcal": 356, "protein": 24.9, "carbs": 2.2, "fat": 27.4, "serving": "1 oz", "serving_g": 28},
    {"name": "Brie cheese", "kcal": 334, "protein": 20.8, "carbs": 0.5, "fat": 27.7, "serving": "1 oz", "serving_g": 28},
    {"name": "Goat cheese", "kcal": 268, "protein": 18.5, "carbs": 0.0, "fat": 21.1, "serving": "1 oz", "serving_g": 28},
    {"name": "American cheese", "kcal": 313, "protein": 18.1, "carbs": 4.4, "fat": 24.6, "serving": "1 slice", "serving_g": 21},
    {"name": "Babybel cheese", "kcal": 313, "protein": 21.4, "carbs": 0.0, "fat": 25.0, "serving": "1 piece", "serving_g": 21},
    {"name": "Queso dip", "kcal": 110, "protein": 4.5, "carbs": 5.0, "fat": 8.0, "serving": "2 tbsp", "serving_g": 30},
    {"name": "Greek yogurt, vanilla", "kcal": 95, "protein": 8.5, "carbs": 13.0, "fat": 1.0, "serving": "1 container", "serving_g": 150},
    {"name": "Greek yogurt, strawberry", "kcal": 95, "protein": 8.5, "carbs": 13.5, "fat": 0.8, "serving": "1 container", "serving_g": 150},
    {"name": "Yogurt tube", "kcal": 86, "protein": 2.8, "carbs": 15.6, "fat": 1.2, "serving": "1 tube", "serving_g": 64},
    {"name": "Kefir", "kcal": 55, "protein": 3.5, "carbs": 5.0, "fat": 2.2, "serving": "1 cup", "serving_g": 245, "cup_g": 245},
    {"name": "Strawberry milk", "kcal": 75, "protein": 3.0, "carbs": 11.0, "fat": 2.0, "serving": "1 cup", "serving_g": 244, "cup_g": 244},
    {"name": "Almond milk, sweetened", "kcal": 38, "protein": 0.6, "carbs": 6.7, "fat": 1.0, "serving": "1 cup", "serving_g": 240, "cup_g": 240},
    {"name": "Almond milk, unsweetened", "kcal": 15, "protein": 0.6, "carbs": 0.6, "fat": 1.1, "serving": "1 cup", "serving_g": 240, "cup_g": 240},
    {"name": "Oat milk", "kcal": 50, "protein": 0.8, "carbs": 7.5, "fat": 1.9, "serving": "1 cup", "serving_g": 240, "cup_g": 240},
    {"name": "Soy milk", "kcal": 43, "protein": 3.3, "carbs": 2.9, "fat": 1.9, "serving": "1 cup", "serving_g": 243, "cup_g": 243},
    # ---- produce round 2 ----
    {"name": "Artichoke", "kcal": 47, "protein": 3.3, "carbs": 10.5, "fat": 0.2, "serving": "1 medium", "serving_g": 120},
    {"name": "Eggplant", "kcal": 25, "protein": 1.0, "carbs": 6.0, "fat": 0.2, "serving": "1 cup", "serving_g": 82, "cup_g": 82},
    {"name": "Butternut squash", "kcal": 45, "protein": 1.0, "carbs": 11.7, "fat": 0.1, "serving": "1 cup", "serving_g": 140, "cup_g": 140},
    {"name": "Okra", "kcal": 31, "protein": 1.9, "carbs": 7.0, "fat": 0.2, "serving": "1 cup", "serving_g": 100, "cup_g": 100},
    {"name": "Beets", "kcal": 43, "protein": 1.6, "carbs": 9.6, "fat": 0.2, "serving": "1 beet", "serving_g": 82},
    {"name": "Cabbage", "kcal": 25, "protein": 1.3, "carbs": 5.8, "fat": 0.1, "serving": "1 cup", "serving_g": 89, "cup_g": 89},
    {"name": "Cauliflower rice", "kcal": 25, "protein": 2.0, "carbs": 5.0, "fat": 0.3, "serving": "1 cup", "serving_g": 107, "cup_g": 107},
    {"name": "Cantaloupe", "kcal": 34, "protein": 0.8, "carbs": 8.2, "fat": 0.2, "serving": "1 cup", "serving_g": 160, "cup_g": 160},
    {"name": "Honeydew", "kcal": 36, "protein": 0.5, "carbs": 9.1, "fat": 0.1, "serving": "1 cup", "serving_g": 170, "cup_g": 170},
    {"name": "Grapefruit", "kcal": 42, "protein": 0.8, "carbs": 10.7, "fat": 0.1, "serving": "1/2 fruit", "serving_g": 123},
    {"name": "Plum", "kcal": 46, "protein": 0.7, "carbs": 11.4, "fat": 0.3, "serving": "1 plum", "serving_g": 66},
    {"name": "Apricot", "kcal": 48, "protein": 1.4, "carbs": 11.1, "fat": 0.4, "serving": "1 apricot", "serving_g": 35},
    {"name": "Nectarine", "kcal": 44, "protein": 1.1, "carbs": 10.6, "fat": 0.3, "serving": "1 nectarine", "serving_g": 142},
    {"name": "Pomegranate", "kcal": 83, "protein": 1.7, "carbs": 18.7, "fat": 1.2, "serving": "1 fruit", "serving_g": 282},
    {"name": "Coconut", "kcal": 354, "protein": 3.3, "carbs": 15.2, "fat": 33.5, "serving": "1 cup shredded", "serving_g": 80, "cup_g": 80},
    {"name": "Dates", "kcal": 282, "protein": 2.5, "carbs": 75.0, "fat": 0.4, "serving": "1 date", "serving_g": 24},
    {"name": "Figs", "kcal": 74, "protein": 0.8, "carbs": 19.2, "fat": 0.3, "serving": "1 fig", "serving_g": 50},
    {"name": "Papaya", "kcal": 43, "protein": 0.5, "carbs": 10.8, "fat": 0.3, "serving": "1 cup", "serving_g": 145, "cup_g": 145},
    {"name": "Dragon fruit", "kcal": 60, "protein": 1.2, "carbs": 13.0, "fat": 0.4, "serving": "1 cup", "serving_g": 180, "cup_g": 180},
    # ---- desserts round 2 ----
    {"name": "Ice cream, mint chip", "kcal": 220, "protein": 3.6, "carbs": 26.0, "fat": 11.5, "serving": "1/2 cup", "serving_g": 66, "cup_g": 132},
    {"name": "Ice cream, cookies and cream", "kcal": 225, "protein": 3.5, "carbs": 27.0, "fat": 11.5, "serving": "1/2 cup", "serving_g": 66, "cup_g": 132},
    {"name": "Ice cream, strawberry", "kcal": 195, "protein": 3.2, "carbs": 24.0, "fat": 9.5, "serving": "1/2 cup", "serving_g": 66, "cup_g": 132},
    {"name": "Ice cream, rocky road", "kcal": 235, "protein": 3.8, "carbs": 28.0, "fat": 12.5, "serving": "1/2 cup", "serving_g": 66, "cup_g": 132},
    {"name": "Ice cream, salted caramel", "kcal": 230, "protein": 3.5, "carbs": 29.0, "fat": 11.0, "serving": "1/2 cup", "serving_g": 66, "cup_g": 132},
    {"name": "Ice cream, coffee", "kcal": 215, "protein": 3.8, "carbs": 24.0, "fat": 11.5, "serving": "1/2 cup", "serving_g": 66, "cup_g": 132},
    {"name": "Gelato", "kcal": 160, "protein": 3.0, "carbs": 22.0, "fat": 6.5, "serving": "1/2 cup", "serving_g": 90, "cup_g": 180},
    {"name": "Sorbet", "kcal": 115, "protein": 0.5, "carbs": 29.0, "fat": 0.2, "serving": "1/2 cup", "serving_g": 100, "cup_g": 200},
    {"name": "Italian ice", "kcal": 95, "protein": 0.0, "carbs": 24.0, "fat": 0.0, "serving": "1 cup", "serving_g": 175, "cup_g": 175},
    {"name": "Soft serve ice cream", "kcal": 190, "protein": 4.5, "carbs": 24.0, "fat": 8.5, "serving": "1 cone", "serving_g": 125},
    {"name": "Klondike bar", "kcal": 284, "protein": 3.4, "carbs": 31.8, "fat": 15.9, "serving": "1 bar", "serving_g": 88},
    {"name": "Blondie", "kcal": 400, "protein": 4.5, "carbs": 58.0, "fat": 17.0, "serving": "1 square", "serving_g": 60},
    {"name": "Lemon bar", "kcal": 370, "protein": 3.5, "carbs": 55.0, "fat": 15.5, "serving": "1 bar", "serving_g": 65},
    {"name": "Cosmic Brownie", "kcal": 430, "protein": 3.0, "carbs": 62.0, "fat": 19.0, "serving": "1 brownie", "serving_g": 62},
    {"name": "Oatmeal raisin cookie", "kcal": 435, "protein": 5.0, "carbs": 65.0, "fat": 17.0, "serving": "1 cookie", "serving_g": 30},
    {"name": "Sugar cookie", "kcal": 450, "protein": 4.5, "carbs": 64.0, "fat": 19.5, "serving": "1 cookie", "serving_g": 30},
    {"name": "Peanut butter cookie", "kcal": 475, "protein": 8.0, "carbs": 53.0, "fat": 26.0, "serving": "1 cookie", "serving_g": 32},
    {"name": "Snickerdoodle", "kcal": 440, "protein": 4.0, "carbs": 66.0, "fat": 18.0, "serving": "1 cookie", "serving_g": 30},
    {"name": "Fortune cookie", "kcal": 378, "protein": 3.0, "carbs": 84.0, "fat": 2.7, "serving": "1 cookie", "serving_g": 8},
    {"name": "Macaron", "kcal": 430, "protein": 7.0, "carbs": 55.0, "fat": 20.0, "serving": "1 cookie", "serving_g": 22},
    {"name": "Banana split", "kcal": 180, "protein": 2.8, "carbs": 28.0, "fat": 6.5, "serving": "1 split", "serving_g": 250},
    {"name": "Bread pudding", "kcal": 230, "protein": 5.0, "carbs": 33.0, "fat": 9.0, "serving": "1/2 cup", "serving_g": 125, "cup_g": 250},
    {"name": "Tiramisu", "kcal": 280, "protein": 5.0, "carbs": 30.0, "fat": 15.5, "serving": "1 slice", "serving_g": 110},
    {"name": "Pumpkin pie", "kcal": 243, "protein": 4.0, "carbs": 34.0, "fat": 10.5, "serving": "1 slice", "serving_g": 125},
    {"name": "Pecan pie", "kcal": 405, "protein": 4.5, "carbs": 54.0, "fat": 20.0, "serving": "1 slice", "serving_g": 115},
    {"name": "Key lime pie", "kcal": 290, "protein": 4.5, "carbs": 40.0, "fat": 12.5, "serving": "1 slice", "serving_g": 120},
    {"name": "Chocolate cake", "kcal": 370, "protein": 4.5, "carbs": 53.0, "fat": 16.0, "serving": "1 slice", "serving_g": 95},
    {"name": "Birthday cake", "kcal": 380, "protein": 3.5, "carbs": 56.0, "fat": 16.0, "serving": "1 slice", "serving_g": 90},
    {"name": "Red velvet cake", "kcal": 365, "protein": 4.0, "carbs": 52.0, "fat": 15.5, "serving": "1 slice", "serving_g": 95},
    {"name": "Carrot cake", "kcal": 390, "protein": 4.5, "carbs": 48.0, "fat": 20.0, "serving": "1 slice", "serving_g": 100},
    {"name": "Angel food cake", "kcal": 257, "protein": 6.0, "carbs": 58.0, "fat": 0.3, "serving": "1 slice", "serving_g": 55},
    {"name": "Pound cake", "kcal": 390, "protein": 5.0, "carbs": 53.0, "fat": 17.5, "serving": "1 slice", "serving_g": 80},
    {"name": "Coffee cake", "kcal": 350, "protein": 4.5, "carbs": 52.0, "fat": 14.0, "serving": "1 slice", "serving_g": 75},
    {"name": "Jelly donut", "kcal": 310, "protein": 4.5, "carbs": 45.0, "fat": 12.5, "serving": "1 donut", "serving_g": 85},
    {"name": "Boston cream donut", "kcal": 300, "protein": 4.5, "carbs": 42.0, "fat": 13.0, "serving": "1 donut", "serving_g": 95},
    {"name": "Donut holes", "kcal": 400, "protein": 4.0, "carbs": 52.0, "fat": 20.0, "serving": "4 holes", "serving_g": 52},
    {"name": "Danish pastry", "kcal": 365, "protein": 5.0, "carbs": 47.0, "fat": 17.5, "serving": "1 pastry", "serving_g": 85},
    {"name": "Baklava", "kcal": 430, "protein": 5.5, "carbs": 52.0, "fat": 23.0, "serving": "1 piece", "serving_g": 55},
    # ---- branded foods (label values) ----
    {"name": "Skippy Creamy Peanut Butter", "kcal": 594, "protein": 21.9, "carbs": 18.8, "fat": 50.0, "serving": "2 tbsp", "serving_g": 32},
    {"name": "Jif Creamy Peanut Butter", "kcal": 594, "protein": 21.9, "carbs": 25.0, "fat": 50.0, "serving": "2 tbsp", "serving_g": 32},
    {"name": "Heinz Ketchup", "kcal": 103, "protein": 1.2, "carbs": 23.0, "fat": 0.1, "serving": "1 tbsp", "serving_g": 17},
    {"name": "Hellmann's Mayonnaise", "kcal": 720, "protein": 0.9, "carbs": 1.4, "fat": 79.0, "serving": "1 tbsp", "serving_g": 14},
    {"name": "Hidden Valley Ranch Dressing", "kcal": 467, "protein": 0.0, "carbs": 6.7, "fat": 46.7, "serving": "2 tbsp", "serving_g": 30},
    {"name": "Philadelphia Cream Cheese", "kcal": 345, "protein": 6.9, "carbs": 6.9, "fat": 32.8, "serving": "2 tbsp", "serving_g": 29},
    {"name": "Smucker's Strawberry Jam", "kcal": 250, "protein": 0.0, "carbs": 65.0, "fat": 0.0, "serving": "1 tbsp", "serving_g": 20},
    {"name": "Sweet Baby Ray's BBQ Sauce", "kcal": 189, "protein": 0.0, "carbs": 47.3, "fat": 0.0, "serving": "2 tbsp", "serving_g": 37},
    {"name": "Lay's Classic Potato Chips", "kcal": 571, "protein": 7.1, "carbs": 53.6, "fat": 35.7, "serving": "1 oz", "serving_g": 28},
    {"name": "Lay's Sour Cream & Onion Chips", "kcal": 536, "protein": 7.1, "carbs": 57.1, "fat": 32.1, "serving": "1 oz", "serving_g": 28},
    {"name": "Takis Fuego", "kcal": 500, "protein": 7.1, "carbs": 60.7, "fat": 28.6, "serving": "1 oz", "serving_g": 28},
    {"name": "Cheetos Flamin' Hot Crunchy", "kcal": 536, "protein": 3.6, "carbs": 53.6, "fat": 35.7, "serving": "1 oz", "serving_g": 28},
    {"name": "Pirate's Booty", "kcal": 500, "protein": 7.1, "carbs": 64.3, "fat": 21.4, "serving": "1 oz", "serving_g": 28},
    {"name": "Smartfood White Cheddar Popcorn", "kcal": 571, "protein": 10.7, "carbs": 50.0, "fat": 35.7, "serving": "1 oz", "serving_g": 28},
    {"name": "Eggo Waffles", "kcal": 257, "protein": 5.7, "carbs": 41.4, "fat": 7.1, "serving": "2 waffles", "serving_g": 70},
    {"name": "Quaker Chewy Granola Bar", "kcal": 417, "protein": 4.2, "carbs": 70.8, "fat": 12.5, "serving": "1 bar", "serving_g": 24},
    {"name": "Nature Valley Granola Bars", "kcal": 452, "protein": 9.5, "carbs": 69.0, "fat": 14.3, "serving": "2 bars", "serving_g": 42},
    {"name": "Belvita Breakfast Biscuits", "kcal": 460, "protein": 6.0, "carbs": 72.0, "fat": 16.0, "serving": "1 pack", "serving_g": 50},
    {"name": "Kodiak Cakes Pancake Mix", "kcal": 349, "protein": 22.2, "carbs": 58.7, "fat": 4.0, "serving": "1/2 cup mix", "serving_g": 63},
    {"name": "Chobani Greek Yogurt, plain nonfat", "kcal": 53, "protein": 10.0, "carbs": 4.0, "fat": 0.0, "serving": "1 container", "serving_g": 150},
    {"name": "Yoplait Original Strawberry Yogurt", "kcal": 82, "protein": 2.9, "carbs": 15.3, "fat": 0.9, "serving": "1 container", "serving_g": 170},
    {"name": "Fairlife Whole Milk", "kcal": 63, "protein": 5.4, "carbs": 2.5, "fat": 3.3, "serving": "1 cup", "serving_g": 240, "cup_g": 240},
    {"name": "Starbucks Pink Drink", "kcal": 27, "protein": 0.5, "carbs": 5.9, "fat": 0.7, "serving": "1 bottle", "serving_g": 411},
    {"name": "Gatorade Zero", "kcal": 2, "protein": 0.0, "carbs": 0.4, "fat": 0.0, "serving": "1 bottle", "serving_g": 591},
    {"name": "Powerade", "kcal": 21, "protein": 0.0, "carbs": 5.4, "fat": 0.0, "serving": "20 oz", "serving_g": 591},
    {"name": "Celsius Energy Drink", "kcal": 4, "protein": 0.0, "carbs": 0.8, "fat": 0.0, "serving": "12 oz", "serving_g": 355},
    {"name": "Tropicana Orange Juice", "kcal": 46, "protein": 0.8, "carbs": 10.4, "fat": 0.5, "serving": "8 oz", "serving_g": 240},
    {"name": "Nesquik Chocolate Milk", "kcal": 83, "protein": 3.3, "carbs": 11.7, "fat": 2.5, "serving": "1 cup", "serving_g": 240, "cup_g": 240},
    {"name": "DiGiorno Frozen Pizza", "kcal": 252, "protein": 10.8, "carbs": 25.9, "fat": 11.5, "serving": "1/6 pizza", "serving_g": 139},
    {"name": "Stouffer's Mac & Cheese", "kcal": 156, "protein": 6.2, "carbs": 15.6, "fat": 7.6, "serving": "1 cup", "serving_g": 225, "cup_g": 225},
    {"name": "Hot Pockets, Pepperoni Pizza", "kcal": 244, "protein": 9.4, "carbs": 27.6, "fat": 10.2, "serving": "1 pocket", "serving_g": 127},
    {"name": "Häagen-Dazs Vanilla Ice Cream", "kcal": 262, "protein": 4.6, "carbs": 21.5, "fat": 17.3, "serving": "2/3 cup", "serving_g": 130, "cup_g": 195},
    {"name": "Tyson Chicken Nuggets", "kcal": 274, "protein": 16.7, "carbs": 14.3, "fat": 15.5, "serving": "4 nuggets", "serving_g": 84},
    {"name": "Wonder Bread", "kcal": 266, "protein": 8.0, "carbs": 49.0, "fat": 3.4, "serving": "1 slice", "serving_g": 29},
    {"name": "Thomas' Bagels, plain", "kcal": 284, "protein": 10.5, "carbs": 53.7, "fat": 2.1, "serving": "1 bagel", "serving_g": 95},
    {"name": "Thomas' English Muffins", "kcal": 213, "protein": 8.2, "carbs": 41.0, "fat": 1.6, "serving": "1 muffin", "serving_g": 61},
    {"name": "Mission Flour Tortillas", "kcal": 286, "protein": 7.1, "carbs": 49.0, "fat": 7.1, "serving": "1 tortilla", "serving_g": 49},
    # ---- branded foods round 2 ----
    {"name": "Keebler Club Crackers", "kcal": 500, "protein": 3.6, "carbs": 64.3, "fat": 21.4, "serving": "4 crackers", "serving_g": 14},
    {"name": "Keebler Fudge Stripes Cookies", "kcal": 500, "protein": 3.6, "carbs": 67.9, "fat": 25.0, "serving": "2 cookies", "serving_g": 28},
    {"name": "Keebler Chips Deluxe Cookies", "kcal": 500, "protein": 3.3, "carbs": 63.3, "fat": 26.7, "serving": "2 cookies", "serving_g": 30},
    {"name": "Town House Crackers", "kcal": 500, "protein": 3.1, "carbs": 62.5, "fat": 25.0, "serving": "5 crackers", "serving_g": 16},
    {"name": "Häagen-Dazs Chocolate Ice Cream", "kcal": 246, "protein": 4.6, "carbs": 24.0, "fat": 15.0, "serving": "2/3 cup", "serving_g": 130, "cup_g": 195},
    {"name": "Häagen-Dazs Coffee Ice Cream", "kcal": 250, "protein": 4.6, "carbs": 23.0, "fat": 15.4, "serving": "2/3 cup", "serving_g": 130, "cup_g": 195},
    {"name": "Häagen-Dazs Strawberry Ice Cream", "kcal": 231, "protein": 4.6, "carbs": 24.6, "fat": 13.8, "serving": "2/3 cup", "serving_g": 130, "cup_g": 195},
    {"name": "Häagen-Dazs Dulce de Leche Ice Cream", "kcal": 269, "protein": 4.6, "carbs": 28.5, "fat": 15.4, "serving": "2/3 cup", "serving_g": 130, "cup_g": 195},
    {"name": "Häagen-Dazs Mango Sorbet", "kcal": 130, "protein": 0.8, "carbs": 32.0, "fat": 0.0, "serving": "2/3 cup", "serving_g": 130, "cup_g": 195},
    {"name": "Breyers Natural Vanilla Ice Cream", "kcal": 182, "protein": 3.4, "carbs": 20.5, "fat": 10.2, "serving": "2/3 cup", "serving_g": 88, "cup_g": 132},
    {"name": "Breyers Chocolate Ice Cream", "kcal": 193, "protein": 3.4, "carbs": 24.0, "fat": 9.1, "serving": "2/3 cup", "serving_g": 88, "cup_g": 132},
    {"name": "Talenti Gelato, Mediterranean Mint", "kcal": 205, "protein": 3.8, "carbs": 27.0, "fat": 9.5, "serving": "2/3 cup", "serving_g": 122, "cup_g": 183},
    {"name": "Ben & Jerry's Vanilla", "kcal": 234, "protein": 4.3, "carbs": 23.4, "fat": 14.1, "serving": "2/3 cup", "serving_g": 141, "cup_g": 212},
    {"name": "Oreo, original", "kcal": 483, "protein": 5.0, "carbs": 67.0, "fat": 20.7, "serving": "3 cookies", "serving_g": 34},
    {"name": "Oreo, Double Stuf", "kcal": 500, "protein": 3.3, "carbs": 68.0, "fat": 23.3, "serving": "2 cookies", "serving_g": 29},
    {"name": "Chips Ahoy! Cookies", "kcal": 483, "protein": 4.8, "carbs": 66.0, "fat": 22.0, "serving": "3 cookies", "serving_g": 33},
    {"name": "Nilla Wafers", "kcal": 455, "protein": 3.4, "carbs": 75.0, "fat": 15.2, "serving": "8 wafers", "serving_g": 30},
    {"name": "Teddy Grahams", "kcal": 433, "protein": 6.7, "carbs": 73.3, "fat": 13.3, "serving": "24 pieces", "serving_g": 30},
    {"name": "Animal Crackers, Barnum's", "kcal": 433, "protein": 6.7, "carbs": 76.7, "fat": 10.0, "serving": "12 crackers", "serving_g": 30},
    {"name": "Triscuit", "kcal": 429, "protein": 10.7, "carbs": 67.9, "fat": 14.3, "serving": "6 crackers", "serving_g": 28},
    {"name": "Saltine Crackers, Premium", "kcal": 400, "protein": 6.7, "carbs": 73.3, "fat": 10.0, "serving": "5 crackers", "serving_g": 15},
    {"name": "Cheez-It, original", "kcal": 500, "protein": 10.0, "carbs": 56.7, "fat": 26.7, "serving": "27 crackers", "serving_g": 30},
    {"name": "Cheez-It, White Cheddar", "kcal": 500, "protein": 10.0, "carbs": 60.0, "fat": 23.3, "serving": "25 crackers", "serving_g": 30},
    {"name": "Goldfish, Cheddar (Pepperidge Farm)", "kcal": 467, "protein": 10.0, "carbs": 63.3, "fat": 16.7, "serving": "55 pieces", "serving_g": 30},
    {"name": "Combos, Cheddar Cheese", "kcal": 500, "protein": 7.1, "carbs": 60.7, "fat": 25.0, "serving": "1 oz", "serving_g": 28},
    {"name": "Planters Dry Roasted Peanuts", "kcal": 571, "protein": 25.0, "carbs": 21.4, "fat": 50.0, "serving": "1 oz", "serving_g": 28},
    {"name": "Planters Mixed Nuts", "kcal": 607, "protein": 21.4, "carbs": 17.9, "fat": 53.6, "serving": "1 oz", "serving_g": 28},
    {"name": "Blue Diamond Almonds, roasted salted", "kcal": 607, "protein": 21.4, "carbs": 17.9, "fat": 53.6, "serving": "1 oz", "serving_g": 28},
    {"name": "Kind Bar, Dark Chocolate Nuts", "kcal": 450, "protein": 12.5, "carbs": 40.0, "fat": 30.0, "serving": "1 bar", "serving_g": 40},
    {"name": "Larabar, Cashew Cookie", "kcal": 442, "protein": 9.3, "carbs": 51.2, "fat": 25.6, "serving": "1 bar", "serving_g": 43},
    {"name": "RXBar, Chocolate Sea Salt", "kcal": 404, "protein": 23.1, "carbs": 44.2, "fat": 17.3, "serving": "1 bar", "serving_g": 52},
    {"name": "Barebell Protein Bar", "kcal": 360, "protein": 36.4, "carbs": 30.9, "fat": 12.7, "serving": "1 bar", "serving_g": 55},
    {"name": "Quest Bar, Cookies & Cream", "kcal": 345, "protein": 35.0, "carbs": 36.7, "fat": 14.5, "serving": "1 bar", "serving_g": 60},
    {"name": "Nutri-Grain Bar, strawberry", "kcal": 351, "protein": 5.4, "carbs": 67.6, "fat": 9.5, "serving": "1 bar", "serving_g": 37},
    {"name": "Kellogg's Special K Pastry Crisps", "kcal": 400, "protein": 4.0, "carbs": 80.0, "fat": 8.0, "serving": "1 pouch", "serving_g": 25},
    {"name": "Welch's Fruit Snacks", "kcal": 357, "protein": 3.6, "carbs": 82.1, "fat": 0.0, "serving": "1 pouch", "serving_g": 28},
    {"name": "Mott's Fruit Snacks", "kcal": 350, "protein": 0.0, "carbs": 85.0, "fat": 0.0, "serving": "1 pouch", "serving_g": 23},
    {"name": "Gushers", "kcal": 368, "protein": 0.0, "carbs": 84.2, "fat": 2.6, "serving": "1 pouch", "serving_g": 23},
    {"name": "Fruit Roll-Ups", "kcal": 357, "protein": 0.0, "carbs": 85.7, "fat": 3.6, "serving": "1 roll", "serving_g": 14},
    {"name": "Dunkaroos", "kcal": 462, "protein": 3.8, "carbs": 73.1, "fat": 19.2, "serving": "1 tray", "serving_g": 28},
    {"name": "Handi-Snacks Oreo Cookie Sticks", "kcal": 467, "protein": 3.3, "carbs": 66.7, "fat": 20.0, "serving": "1 pack", "serving_g": 29},
    {"name": "Jell-O Gelatin, strawberry", "kcal": 381, "protein": 7.1, "carbs": 88.1, "fat": 0.0, "serving": "1 snack cup", "serving_g": 96},
    {"name": "Snack Pack Pudding, chocolate", "kcal": 109, "protein": 1.1, "carbs": 20.7, "fat": 2.7, "serving": "1 cup", "serving_g": 92},
    {"name": "Hunt's Snack Pack, vanilla", "kcal": 119, "protein": 1.1, "carbs": 21.7, "fat": 3.3, "serving": "1 cup", "serving_g": 92},
    {"name": "Kool-Aid Jammers", "kcal": 23, "protein": 0.0, "carbs": 5.6, "fat": 0.0, "serving": "1 pouch", "serving_g": 177},
    {"name": "Hi-C Flashin' Fruit Punch", "kcal": 22, "protein": 0.0, "carbs": 5.6, "fat": 0.0, "serving": "1 box", "serving_g": 177},
    {"name": "Mott's Apple Juice", "kcal": 46, "protein": 0.0, "carbs": 11.3, "fat": 0.0, "serving": "8 oz", "serving_g": 240},
    {"name": "Ocean Spray Cranberry Cocktail", "kcal": 54, "protein": 0.0, "carbs": 13.8, "fat": 0.0, "serving": "8 oz", "serving_g": 240},
    {"name": "V8 Vegetable Juice", "kcal": 21, "protein": 0.8, "carbs": 4.2, "fat": 0.0, "serving": "8 oz", "serving_g": 243},
    {"name": "Clamato", "kcal": 25, "protein": 0.4, "carbs": 5.0, "fat": 0.0, "serving": "8 oz", "serving_g": 240},
    {"name": "San Pellegrino Limonata", "kcal": 40, "protein": 0.0, "carbs": 10.0, "fat": 0.0, "serving": "1 can", "serving_g": 330},
    {"name": "LaCroix Sparkling Water", "kcal": 0, "protein": 0.0, "carbs": 0.0, "fat": 0.0, "serving": "1 can", "serving_g": 355},
    {"name": "Bubly Sparkling Water", "kcal": 0, "protein": 0.0, "carbs": 0.0, "fat": 0.0, "serving": "1 can", "serving_g": 355},
    {"name": "Monster Energy, original", "kcal": 47, "protein": 0.0, "carbs": 11.3, "fat": 0.0, "serving": "16 oz", "serving_g": 473},
    {"name": "Bang Energy", "kcal": 0, "protein": 0.0, "carbs": 0.0, "fat": 0.0, "serving": "16 oz", "serving_g": 473},
    {"name": "G Fuel, canned", "kcal": 4, "protein": 0.0, "carbs": 0.8, "fat": 0.0, "serving": "16 oz", "serving_g": 473},
    {"name": "Alani Nu Energy", "kcal": 4, "protein": 0.0, "carbs": 0.8, "fat": 0.0, "serving": "12 oz", "serving_g": 355},
    {"name": "Starbucks Cold Brew, canned", "kcal": 6, "protein": 0.6, "carbs": 1.2, "fat": 0.0, "serving": "1 can", "serving_g": 325},
    {"name": "Dunkin' Iced Coffee, bottled", "kcal": 62, "protein": 2.4, "carbs": 10.8, "fat": 1.0, "serving": "1 bottle", "serving_g": 405},
    {"name": "Chobani Flip, Key Lime Crumble", "kcal": 110, "protein": 7.3, "carbs": 16.4, "fat": 2.3, "serving": "1 container", "serving_g": 128},
    {"name": "Chobani Greek Yogurt, strawberry nonfat", "kcal": 80, "protein": 8.0, "carbs": 12.0, "fat": 0.0, "serving": "1 container", "serving_g": 150},
    {"name": "Siggi's Yogurt, plain 0%", "kcal": 60, "protein": 10.7, "carbs": 4.7, "fat": 0.0, "serving": "1 container", "serving_g": 150},
    {"name": "Two Good Greek Yogurt, vanilla", "kcal": 53, "protein": 8.0, "carbs": 2.7, "fat": 1.3, "serving": "1 container", "serving_g": 150},
    {"name": "Dannon Light & Fit Greek, strawberry", "kcal": 53, "protein": 8.0, "carbs": 5.3, "fat": 0.0, "serving": "1 container", "serving_g": 150},
    {"name": "GoGo SqueeZ Applesauce", "kcal": 63, "protein": 0.0, "carbs": 15.6, "fat": 0.0, "serving": "1 pouch", "serving_g": 90},
    {"name": "Mott's Applesauce, unsweetened", "kcal": 44, "protein": 0.0, "carbs": 11.5, "fat": 0.0, "serving": "1 cup", "serving_g": 111},
    {"name": "Dole Fruit Cup, peaches", "kcal": 62, "protein": 0.8, "carbs": 15.4, "fat": 0.0, "serving": "1 cup", "serving_g": 113},
    {"name": "Del Monte Fruit Cup, mixed fruit", "kcal": 60, "protein": 0.8, "carbs": 14.7, "fat": 0.0, "serving": "1 cup", "serving_g": 113},
]

_WORD_RE = re.compile(r"[a-z0-9]+")


def normalize_food_text(s: str) -> str:
    """Lowercase, strip apostrophes, and normalize punctuation to spaces."""
    s = (s or "").lower().replace("'", "").replace("\u2019", "")
    return " ".join(_WORD_RE.findall(s))


def stem_token(t: str) -> str:
    """Lightweight singularizer for English food search tokens."""
    if len(t) > 4 and t.endswith("ies"):
        return t[:-3] + "y"
    if len(t) > 4 and t.endswith("es") and not t.endswith(("cheese", "oes")):
        return t[:-2]
    if len(t) > 3 and t.endswith("s") and not t.endswith(("ss", "us")):
        return t[:-1]
    return t


def infer_category(name: str, existing: str = "") -> str:
    """Infer a coarse food category for UI filter pills."""
    if existing:
        return existing
    n = normalize_food_text(name)
    if any(k in n for k in (
        "mcdonald", "chick fil a", "chipotle", "taco bell", "wendy", "burger king",
        "five guys", "shake shack", "in n out", "culver", "wingstop", "raising cane",
        "popeyes", "kfc", "subway", "jersey mike", "panera", "domino", "little caesars",
        "papa john", "pizza hut", "crumbl", "krispy kreme", "dunkin", "starbucks",
        "panda express", "cava", "sweetgreen", "arby", "dairy queen", "sonic",
        "whataburger", "big mac", "whopper", "quarter pounder", "mcnuggets",
        "crunchwrap", "frosty", "blizzard", "mcflurry", "mcchicken", "filet o fish",
    )):
        return "fast_food"
    if any(k in n for k in (
        "milk", "coffee", "latte", "espresso", "tea", "juice", "soda", "coke", "pepsi",
        "sprite", "dr pepper", "mountain dew", "gatorade", "powerade", "red bull",
        "monster", "celsius", "alani", "prime", "shake", "smoothie", "water", "beer",
        "wine", "seltzer", "kombucha", "lemonade", "cocoa", "hot chocolate", "energy",
    )):
        return "drinks"
    if any(k in n for k in (
        "chicken", "turkey", "beef", "steak", "pork", "salmon", "tuna", "shrimp",
        "fish", "cod", "tilapia", "egg", "tofu", "tempeh", "seitan", "bacon",
        "sausage", "ham", "salami", "pepperoni", "lamb", "crab", "lobster", "scallop",
        "jerky", "whey", "protein", "meatball", "bison", "duck",
    )):
        return "protein"
    if any(k in n for k in (
        "yogurt", "cheese", "butter", "cream", "kefir", "cottage", "ricotta", "paneer",
    )):
        return "dairy"
    if any(k in n for k in (
        "apple", "banana", "orange", "berry", "berries", "grape", "mango", "melon",
        "peach", "pear", "kiwi", "cherry", "cherries", "plum", "pineapple", "avocado",
        "broccoli", "carrot", "spinach", "potato", "corn", "bean", "pepper", "cucumber",
        "tomato", "mushroom", "zucchini", "asparagus", "cauliflower", "kale", "lettuce",
        "onion", "cabbage", "beet", "pea", "okra", "celery", "olive", "squash",
    )):
        return "produce"
    if any(k in n for k in (
        "rice", "bread", "pasta", "spaghetti", "penne", "noodle", "oat", "cereal",
        "bagel", "tortilla", "pita", "naan", "quinoa", "couscous", "muffin", "croissant",
        "waffle", "pancake", "toast", "bun", "roll", "biscuit", "grits",
    )):
        return "grains"
    if any(k in n for k in (
        "chip", "cookie", "bar", "candy", "chocolate", "ice cream", "popcorn",
        "pretzel", "cracker", "donut", "brownie", "cake", "pie", "gelato", "sorbet",
        "almond", "peanut", "cashew", "walnut", "pecan", "pistachio", "trail mix",
        "hummus", "sauce", "dressing", "ketchup", "mayo", "syrup", "jam", "honey",
    )):
        return "snacks"
    return "meals"


def _merge_foods() -> list[dict]:
    merged: list[dict] = []
    seen: set[str] = set()
    for raw in list(BASE_FOODS) + list(EXTRA_FOODS) + list(WHOLE_FOODS_5000):
        name = (raw.get("name") or "").strip()
        if not name:
            continue
        key = name.lower()
        if key in seen:
            continue
        seen.add(key)
        entry = dict(raw)
        entry["curated"] = True
        entry["category"] = infer_category(name, entry.get("category", ""))
        merged.append(entry)
    return merged


FOODS: list[dict] = _merge_foods()
_FOODS_BY_NAME: dict[str, dict] = {f["name"].lower(): f for f in FOODS}

_SEARCH_CACHE: dict[int, tuple[str, tuple[str, ...], str, tuple[str, ...], bool]] = {}


def _meta_for(item: dict) -> tuple[str, tuple[str, ...], str, tuple[str, ...], bool]:
    key = id(item)
    cached = _SEARCH_CACHE.get(key)
    if cached is not None:
        return cached
    name = item.get("name") or ""
    name_norm = normalize_food_text(name)
    name_words = tuple(name_norm.split())
    extra = " ".join(x for x in (item.get("aliases") or "", item.get("brand") or "") if x)
    full_norm = (name_norm + " " + normalize_food_text(extra)).strip() if extra else name_norm
    full_words = tuple(full_norm.split())
    meta = (name_norm, name_words, full_norm, full_words, bool(item.get("curated")))
    _SEARCH_CACHE[key] = meta
    return meta


def search_foods(items: list[dict], query: str, limit: int = 50, category: str = "") -> list[dict]:
    """Multi-token, word-order-independent ranked food search."""
    cat = (category or "").strip().lower()
    if cat and cat not in ("all", "recent"):
        pool = [f for f in items if (f.get("category") or "") == cat]
    else:
        pool = items

    q_norm = normalize_food_text(query)
    if not q_norm:
        curated = [f for f in pool if f.get("curated")]
        if len(curated) >= limit:
            return curated[:limit]
        rest = [f for f in pool if not f.get("curated")]
        return (curated + rest)[:limit]

    q_tokens = q_norm.split()
    q_stems = [stem_token(t) for t in q_tokens]
    ranked: list[tuple[tuple[int, int, int, str], dict]] = []

    for item in pool:
        name_norm, name_words, full_norm, full_words, is_curated = _meta_for(item)
        if not name_norm:
            continue
        # Every query token (or its stem) must appear in the normalized search text.
        matched = True
        for qt, qs in zip(q_tokens, q_stems):
            if qt not in full_norm and qs not in full_norm:
                matched = False
                break
        if not matched:
            continue

        name_stems = {stem_token(w) for w in name_words}
        name_word_set = set(name_words)
        if name_norm == q_norm:
            tier = 0
        elif name_norm.startswith(q_norm + " ") or (name_words and name_words[0] == q_tokens[0] and name_norm.startswith(q_norm)):
            tier = 1
        elif all((qt in name_word_set or qs in name_stems) for qt, qs in zip(q_tokens, q_stems)) and name_words and (name_words[0] in q_tokens or stem_token(name_words[0]) in q_stems):
            tier = 2
        elif all(any(w.startswith(qt) or w.startswith(qs) for w in name_words) for qt, qs in zip(q_tokens, q_stems)):
            tier = 3
        elif all(any(w.startswith(qt) or w.startswith(qs) for w in full_words) for qt, qs in zip(q_tokens, q_stems)):
            tier = 4
        else:
            tier = 5

        ranked.append(((tier, 0 if is_curated else 1, len(item.get("name") or ""), (item.get("name") or "").lower()), item))

    ranked.sort(key=lambda pair: pair[0])
    return [pair[1] for pair in ranked[:limit]]


OZ_G = 28.3495


def macros_for(food: dict, grams: float) -> dict:
    """Scale a food's per-100g macros to the given weight in grams."""
    scale = grams / 100.0
    return {
        "calories": round(food["kcal"] * scale, 1),
        "protein_g": round(food["protein"] * scale, 1),
        "carbs_g": round(food["carbs"] * scale, 1),
        "fat_g": round(food["fat"] * scale, 1),
    }

def to_grams(food: dict, quantity: float, unit: str) -> float:
    """Convert a quantity in the given unit to grams for this food."""
    unit = unit.lower()
    if unit in ("g", "gram", "grams"):
        return quantity
    if unit in ("oz", "ounce", "ounces"):
        return quantity * OZ_G
    if unit in ("kg",):
        return quantity * 1000
    if unit in ("cup", "cups"):
        return quantity * food.get("cup_g", food["serving_g"])
    if unit in ("tbsp", "tablespoon", "tablespoons"):
        return quantity * 15.0
    if unit in ("tsp", "teaspoon", "teaspoons"):
        return quantity * 5.0
    if unit in ("serving", "servings"):
        return quantity * food["serving_g"]
    raise ValueError(f"Unknown unit: {unit}")


def search(query: str, limit: int = 20, category: str = "") -> list:
    """Ranked multi-token search over curated food names and aliases."""
    return search_foods(FOODS, query, limit=limit, category=category)


def get(name: str) -> dict | None:
    """Exact (case-insensitive) O(1) lookup by name."""
    return _FOODS_BY_NAME.get((name or "").strip().lower())


for _f in FOODS:
    _meta_for(_f)
