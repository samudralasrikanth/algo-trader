"""Create original, reusable social profile artwork locally, without service calls."""
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from .studio_production import STUDIO, FONT

DEST = STUDIO / "branding"
PROFILES = [
    {
        "platform": "youtube", "name": "Smart Living Studio", "handle": "SmartLivingStudioUS",
        "niche": "Practical home tips and small-space organization",
        "category": "Howto & Style", "color": "#b9e69c",
        "tagline": "Small changes. Easier everyday living.",
        "bio": "Practical ideas for calmer, easier everyday living.\n\nSmart Living Studio shares short English videos about small-space organization, simple home routines, and thoughtful everyday upgrades. Start with what you own, measure before buying, and adapt each idea to your space.\n\nOur demonstrations use AI-generated visuals and synthetic narration. Review product instructions and confirm dimensions before trying an idea.\n\nFollow for useful ideas you can put into action.",
        "avatar": "youtube-avatar.png", "cover": "youtube-banner.png",
        "firstVideo": "3 small kitchen reset moves you can try today", "status": "Profile published; first Short published",
        "url": "https://www.youtube.com/@SmartLivingStudioUS",
        "channelId": "UC2hh-hkZtiHuuoc1NPo6e2w",
    },
    {
        "platform": "instagram", "name": "Smart Living Style", "handle": "smartlivingstyleus",
        "niche": "Affordable everyday fashion and restyling",
        "category": "Digital creator", "color": "#f4b7a2",
        "tagline": "Wear more of what you own.",
        "bio": "Wear more of what you own.\nEasy outfit ideas, restyling & everyday looks.\nAI-created style demonstrations.",
        "avatar": "instagram-avatar.png", "cover": None,
        "firstVideo": "Two easy ways to style a white top", "status": "Creator profile branded; first Reel published",
        "url": "https://www.instagram.com/smartlivingstyleus/",
    },
    {
        "platform": "facebook", "name": "Smart Living Crafts", "handle": "smartlivingcrafts",
        "niche": "Original quick crafts and reuse ideas",
        "category": "Digital creator", "color": "#b9c8ff",
        "tagline": "Make something useful from something ordinary.",
        "bio": "Original quick crafts and clever reuse ideas. Simple supplies. AI-created demonstrations.",
        "avatar": "facebook-avatar.png", "cover": "facebook-cover.png",
        "firstVideo": "Fold a paper airplane from one sheet", "status": "Creator Page branded; first Reel published",
        "url": "https://www.facebook.com/smartlivingcrafts/",
        "pageId": "61597978854009",
    },
]


def font(size):
    return ImageFont.truetype(FONT, size) if FONT else ImageFont.load_default()


def emblem(draw, center, scale, color, variant):
    x, y = center
    def points(values):
        return [(round(x + a * scale), round(y + b * scale)) for a, b in values]
    width = max(2, round(14 * scale))
    if variant == "youtube":
        draw.line(points([(-95, -12), (0, -92), (95, -12)]), fill=color, width=width, joint="curve")
        draw.line(points([(-68, -22), (-68, 83), (68, 83), (68, -22)]), fill=color, width=width, joint="curve")
        draw.line(points([(-30, 28), (-6, 51), (39, 5)]), fill=color, width=width, joint="curve")
    elif variant == "instagram":
        draw.arc((x-25*scale,y-92*scale,x+25*scale,y-42*scale), 180, 450, fill=color, width=width)
        draw.line(points([(0,-43),(0,-15),(-102,49),(102,49),(0,-15)]), fill=color, width=width, joint="curve")
    else:
        draw.line(points([(-93,-65),(93,-65),(0,90),(-93,-65),(0,-5),(93,-65)]), fill=color, width=width, joint="curve")


def create():
    DEST.mkdir(parents=True, exist_ok=True)
    for profile in PROFILES:
        image = Image.new("RGB", (800, 800), "#142c25")
        draw = ImageDraw.Draw(image)
        draw.ellipse((75, 75, 725, 725), fill="#203b31")
        emblem(draw, (400, 400), 2.35, profile["color"], profile["platform"])
        image.save(DEST / profile["avatar"], optimize=True)
        if profile["cover"]:
            youtube = profile["platform"] == "youtube"
            size = (2560, 1440) if youtube else (1640, 924)
            cover = Image.new("RGB", size, "#142c25")
            draw = ImageDraw.Draw(cover)
            mid = size[1] // 2
            left = 800 if youtube else 360
            emblem(draw, (left - 150, mid), .85 if youtube else .7, profile["color"], profile["platform"])
            draw.text((left, mid - 69), profile["name"], font=font(78 if youtube else 66), fill="#faf7ef")
            draw.text((left, mid + 39), profile["tagline"], font=font(37 if youtube else 31), fill=profile["color"])
            cover.save(DEST / profile["cover"], optimize=True)
    (DEST / "profiles.json").write_text(json.dumps({"profiles": PROFILES,
        "serviceCostUSD": 0, "accountStatus": "See each profile's status and the pilot publication record for live videos. Public profiles and API connections are separate.",
        "handles": "Requested handles must be checked on the platforms before use.",
        "country": "Use the owner's actual country when a platform asks. US is the intended audience."}, indent=2) + "\n")
    (DEST / "sources.json").write_text(json.dumps({
        "artwork": "Original house/check, hanger and folded-paper line drawings created for this project.",
        "generator": "nexus_video/local_studio/brand_assets.py using local Pillow",
        "font": FONT, "externalAssets": [], "serviceCostUSD": 0, "apiKeysRequired": [],
        "dimensions": {"avatars": "800x800 PNG", "youtubeBanner": "2560x1440 PNG; centered text and logo", "facebookCover": "1640x924 PNG"},
        "specificationSource": "https://support.google.com/youtube/answer/10456525?hl=en"
    }, indent=2) + "\n")
    return DEST


if __name__ == "__main__":
    print(create())
