from __future__ import annotations

import copy
import re
from pathlib import Path

import pandas as pd
from PIL import Image
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE
from pptx.presentation import Presentation as Deck
from pptx.slide import Slide

from experiments.realistic import NEAREST, ORIGINAL_DQN, REALISTIC, RETRAINED_DQN, describe_gain

DECK_PATH = Path("submission") / "Learning to Dispatch Rescued Food-redesigned.pptx"
RESULTS_DIR = Path("results")
CHARTS_DIR = RESULTS_DIR / "charts"
TEMPLATE_TITLE = "Quiet vs. Busy Hour Regime Analysis (100 Orders)"
ANCHOR_TITLE = "What DQN Learned: Rush-Hour Mechanics & Strategic Deferral"
COMPARISON_TITLE = "Ideal vs. Realistic Delivery Conditions (30 Seeds)"
EFFECTS_TITLE = "Which Conditions Matter Most? (100 Orders, 30 Seeds)"
BACKGROUND_TAG = "{http://schemas.openxmlformats.org/presentationml/2006/main}bg"
PAGE_NUMBER = re.compile(r"^\d+ / \d+$")
OLD_LIMITATION = "Synthetic rush peaks and flat 10% volunteer rejections simplify real Pittsburgh traffic and individual driver habits."
NEW_LIMITATION = "11 delivery conditions are now simulated, but their probabilities and delays are our assumptions, not Pittsburgh data."
OLD_NEXT_STEP = "→ Next step: train on real historical acceptance logs."
NEW_NEXT_STEP = "→ Next step: calibrate on real weather, traffic and driver logs."


def find_slide(deck: Deck, title: str) -> Slide | None:
    return next(
        (
            slide
            for slide in deck.slides
            if any(shape.has_text_frame and shape.text_frame.text == title for shape in slide.shapes)
        ),
        None,
    )


def require_slide(deck: Deck, title: str) -> Slide:
    slide = find_slide(deck, title)
    if slide is None:
        raise ValueError(f"slide not found: {title}")
    return slide


def set_runs(shape, texts: tuple[str, ...]) -> None:
    runs = shape.text_frame.paragraphs[0].runs
    for run, text in zip(runs, texts, strict=True):
        run.text = text


def add_fitted_picture(slide: Slide, frame, chart: Path) -> None:
    with Image.open(chart) as image:
        ratio = image.width / image.height
    width = min(frame.width, int(frame.height * ratio))
    height = int(width / ratio)
    slide.shapes.add_picture(
        str(chart),
        frame.left + (frame.width - width) // 2,
        frame.top + (frame.height - height) // 2,
        width,
        height,
    )


def is_card(shape) -> bool:
    return shape.has_text_frame and len(shape.text_frame.paragraphs[0].runs) == 2


def clone_template(deck: Deck, *, title: str, after: str) -> Slide:
    template = require_slide(deck, TEMPLATE_TITLE)
    slide = deck.slides.add_slide(template.slide_layout)
    background = template._element.cSld.find(BACKGROUND_TAG)
    if background is not None:
        slide._element.cSld.insert(0, copy.deepcopy(background))
    for shape in template.shapes:
        if shape.shape_type == MSO_SHAPE_TYPE.PICTURE:
            continue
        slide.shapes._spTree.append(copy.deepcopy(shape._element))
        added = slide.shapes[-1]
        if added.has_text_frame and added.text_frame.text == TEMPLATE_TITLE:
            set_runs(added, (title,))
    slide_ids = deck.slides._sldIdLst
    entry = slide_ids[-1]
    slide_ids.remove(entry)
    slide_ids.insert(slide_ids.index(find_slide_entry(deck, after)) + 1, entry)
    return slide


def find_slide_entry(deck: Deck, title: str):
    slide_id = require_slide(deck, title).slide_id
    return next(entry for entry in deck.slides._sldIdLst if entry.id == slide_id)


def show_chart(deck: Deck, *, title: str, chart: Path, cards: tuple[tuple[str, str], ...], after: str) -> None:
    slide = find_slide(deck, title) or clone_template(deck, title=title, after=after)
    for shape in [shape for shape in slide.shapes if shape.shape_type == MSO_SHAPE_TYPE.PICTURE]:
        slide.part.drop_rel(shape._element.blip_rId)
        shape._element.getparent().remove(shape._element)
    frame = next(
        shape
        for shape in require_slide(deck, TEMPLATE_TITLE).shapes
        if shape.shape_type == MSO_SHAPE_TYPE.PICTURE
    )
    add_fitted_picture(slide, frame, chart)
    for shape, texts in zip([shape for shape in slide.shapes if is_card(shape)], cards, strict=True):
        set_runs(shape, texts)


def replace_text(deck: Deck, old: str, new: str) -> None:
    for slide in deck.slides:
        for shape in slide.shapes:
            if not shape.has_text_frame:
                continue
            for paragraph in shape.text_frame.paragraphs:
                for run in paragraph.runs:
                    if run.text == old:
                        run.text = new


def renumber(deck: Deck) -> None:
    total = len(deck.slides)
    for number, slide in enumerate(deck.slides, start=1):
        for shape in slide.shapes:
            if not shape.has_text_frame:
                continue
            for run in (run for paragraph in shape.text_frame.paragraphs for run in paragraph.runs):
                if PAGE_NUMBER.match(run.text):
                    run.text = f"{number:02d} / {total}"
                else:
                    run.text = re.sub(r"· \d+ / \d+$", f"· {number:02d} / {total}", run.text)


def build_comparison_cards() -> tuple[tuple[str, str], ...]:
    results = pd.read_csv(RESULTS_DIR / "eval_realistic.csv")
    realistic = results[results["mode"] == REALISTIC]
    small_day, city_day = (realistic[realistic["n_orders"] == size] for size in (100, 500))
    fresh = small_day.groupby("policy")["fresh_on_time_pct"].mean()
    return (
        (
            "The DQN still wins: ",
            f"on 100 realistic orders the original DQN saves {fresh[ORIGINAL_DQN]:.1f}% of fresh orders "
            f"vs. {fresh[NEAREST]:.1f}% for Nearest, although it was trained on ideal days.",
        ),
        (
            "Retraining is mixed: ",
            f"{describe_gain(small_day, RETRAINED_DQN, ORIGINAL_DQN)} points on 100 orders (within chance), "
            f"{describe_gain(city_day, RETRAINED_DQN, ORIGINAL_DQN)} on 500. "
            "Over 3 training runs, seeing the conditions did not help.",
        ),
    )


def build_effect_cards() -> tuple[tuple[str, str], ...]:
    rows = pd.read_csv(RESULTS_DIR / "summary_condition_off.csv", keep_default_na=False)
    fresh = rows[rows["policy"] == RETRAINED_DQN].set_index("disabled")["fresh_on_time_pct_mean"]
    return (
        (
            "Parking costs the most: ",
            f"without it the DQN saves {fresh['parking']:.1f}% of fresh orders instead of {fresh['']:.1f}%. "
            f"Fuel stops ({fresh['fuel']:.1f}%) and bad weather ({fresh['weather']:.1f}%) come next.",
        ),
        (
            "Read with care: ",
            "the DQN does worse with traffic off, probably because it trained with traffic on. "
            "Nearest also loses the most to parking.",
        ),
    )


def main() -> None:
    deck = Presentation(str(DECK_PATH))
    show_chart(
        deck,
        title=COMPARISON_TITLE,
        chart=CHARTS_DIR / "ideal_vs_realistic.png",
        cards=build_comparison_cards(),
        after=ANCHOR_TITLE,
    )
    show_chart(
        deck,
        title=EFFECTS_TITLE,
        chart=CHARTS_DIR / "condition_effects.png",
        cards=build_effect_cards(),
        after=COMPARISON_TITLE,
    )
    replace_text(deck, OLD_LIMITATION, NEW_LIMITATION)
    replace_text(deck, OLD_NEXT_STEP, NEW_NEXT_STEP)
    renumber(deck)
    deck.save(str(DECK_PATH))


if __name__ == "__main__":
    main()
