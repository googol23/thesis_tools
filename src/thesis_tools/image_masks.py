"""Pixel-preserving foreground masks and background processing."""
from PIL import Image, ImageChops, ImageDraw, ImageFilter
from matplotlib.colors import to_rgb


def foreground_mask(size, regions, point, length, feather=0, corner_radius=0):
    """Union masks, feather only outward so protected interiors stay exact."""
    mask = Image.new("L", size, 0)
    for region in regions:
        region_mask = Image.new("L", size, 0)
        draw = ImageDraw.Draw(region_mask)
        kind = region["type"]
        if kind in ("rectangle", "ellipse"):
            a, b = point(region["start"]), point(region["end"])
            box = (min(a[0], b[0]), min(a[1], b[1]),
                   max(a[0], b[0]), max(a[1], b[1]))
            radius = length(region["corner_radius"]) if "corner_radius" in region else corner_radius
            if kind == "rectangle" and radius:
                draw.rounded_rectangle(box, radius=min(radius,(box[2]-box[0])/2,(box[3]-box[1])/2),fill=255)
            else:
                (draw.rectangle if kind == "rectangle" else draw.ellipse)(box, fill=255)
        elif kind == "polygon":
            draw.polygon([point(p) for p in region["points"]], fill=255)
        elif kind == "polyline":
            points = [point(p) for p in region["points"]]
            width = max(1, round(length(region["width"])))
            draw.line(points, fill=255, width=width, joint="curve")
            radius = width / 2
            for x, y in points:
                draw.ellipse((x-radius, y-radius, x+radius, y+radius), fill=255)
        if region.get("softness",0):
            region_mask = region_mask.filter(ImageFilter.GaussianBlur(length(region["softness"])))
        mask = ImageChops.lighter(mask, region_mask)
    if feather:
        mask = ImageChops.lighter(mask, mask.filter(ImageFilter.GaussianBlur(length(feather))))
    return mask


def process_background(image, mask, settings, length):
    """Dim/tint/blur outside the mask without changing the source alpha."""
    if not any(settings[k] for k in ("dim", "tint", "blur", "foreground_tint")):
        return image.copy()
    rgb = image.convert("RGB")
    background = rgb
    if settings["blur"]:
        background = background.filter(ImageFilter.GaussianBlur(length(settings["blur"])))
    if settings["dim"]:
        background = Image.blend(background, Image.new("RGB", image.size), settings["dim"])
    if settings["tint"]:
        color = tuple(round(v * 255) for v in to_rgb(settings["tint_color"]))
        background = Image.blend(background, Image.new("RGB", image.size, color), settings["tint"])
    foreground = rgb
    if settings.get("foreground_tint",0):
        color = tuple(round(v * 255) for v in to_rgb(settings["tint_color"]))
        foreground = Image.blend(rgb, Image.new("RGB", image.size,color), settings["foreground_tint"])
    result = Image.composite(foreground, background, mask)
    if "A" in image.getbands():
        result.putalpha(image.getchannel("A"))
    return result
