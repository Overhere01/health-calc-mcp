"""Expected values are worked by hand from the published equations, not produced by formulas.py."""

import sys
from pathlib import Path

import anyio
import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

import bench
import formulas as f


def test_bmr_and_tdee():
    assert f.bmr("male", 30, 80, 180) == 1780  # 800 + 1125 - 150 + 5
    assert f.bmr("female", 30, 60, 165) == 1320.25  # 600 + 1031.25 - 150 - 161
    assert f.tdee("male", 30, 80, 180, "moderate") == pytest.approx(2759)


def test_macros():
    got = f.macros(2600, 80, 1.8, 30)  # 144 g protein = 576 kcal; 780 kcal fat; 1244 left
    assert got == pytest.approx({"protein_g": 144, "fat_g": 86.667, "carbs_g": 311}, abs=0.01)
    with pytest.raises(ValueError):
        f.macros(1200, 150, 2.5, 30)


def test_egfr_both_sides_of_kappa():
    assert f.egfr("male", 30, 1.0) == pytest.approx(103.8, abs=0.1)
    assert f.egfr("male", 0, 0.9) == pytest.approx(142)
    assert f.egfr("female", 0, 0.7) == pytest.approx(143.7, abs=0.01)
    assert f.egfr("female", 0, 0.35) == pytest.approx(143.704 * 2**0.241)
    assert f.egfr("female", 0, 1.4) == pytest.approx(143.704 / 2**1.2)


def test_parse_answer():
    assert bench.parse_answer("so 10 x 80\nANSWER: 1,780 kcal") == 1780
    assert bench.parse_answer("**ANSWER: 311.5**") == 311.5
    assert bench.parse_answer("ANSWER: 1\nwait\n**Answer:** 2") == 2
    assert bench.parse_answer(r"The final answer is: $\boxed{2,116}$") == 2116
    assert bench.parse_answer("about 1780") is None


def test_server_over_stdio():
    """The real server: units convert, every benchmark question is answerable, bad input is refused."""

    async def run():
        params = StdioServerParameters(command=sys.executable, args=[str(Path(__file__).with_name("server.py"))])
        async with stdio_client(params) as (r, w), ClientSession(r, w) as s:
            await s.initialize()
            for q in bench.questions():
                got = await s.call_tool(q["tool"], q["args"])
                assert not got.is_error, got.content
                assert bench.is_correct(got.structured_content[q["key"]], q["expected"])
            person = {"sex": "male", "age": 30, "weight": 80, "weight_unit": "kg", "height": 180, "height_unit": "cm"}
            for bad in ({"age": 12}, {"height": 70}, {"sex": "unknown"}):
                assert (await s.call_tool("bmr", person | bad)).is_error, bad
            low = {"calories": 800, "weight": 80, "weight_unit": "kg", "protein_g_per_kg": 1.6, "fat_percent": 30}
            assert (await s.call_tool("macros", low)).is_error

    anyio.run(run)
