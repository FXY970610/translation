"""
生成应用图标
"""

from PIL import Image, ImageDraw, ImageFont
import os

def create_icon(size=256):
    """创建应用图标"""
    img = Image.new('RGBA', (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # 圆形背景渐变模拟
    margin = size // 16
    for i in range(size - 2 * margin):
        ratio = i / (size - 2 * margin)
        r = int(2 + ratio * (79 - 2))
        g = int(136 + ratio * (195 - 136))
        b = int(209 + ratio * (247 - 209))
        color = (r, g, b, 255)

    # 绘制圆形
    cx, cy = size // 2, size // 2
    radius = size // 2 - margin
    draw.ellipse(
        [cx - radius, cy - radius, cx + radius, cy + radius],
        fill=(79, 195, 247, 255),
        outline=(179, 229, 252, 255),
        width=max(2, size // 64)
    )

    # 内部高光
    inner_radius = int(radius * 0.75)
    draw.ellipse(
        [cx - inner_radius, cy - int(inner_radius * 0.9),
         cx + inner_radius, cy + int(inner_radius * 0.1)],
        fill=(129, 212, 250, 100)
    )

    # 文字 "译"
    try:
        font_size = int(size * 0.45)
        font = ImageFont.truetype("msyh.ttc", font_size)
    except:
        try:
            font = ImageFont.truetype("C:/Windows/Fonts/msyh.ttc", int(size * 0.45))
        except:
            font = ImageFont.load_default()

    text = "译"
    bbox = draw.textbbox((0, 0), text, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    tx = (size - tw) // 2 - bbox[0]
    ty = (size - th) // 2 - bbox[1]

    # 文字阴影
    draw.text((tx + 2, ty + 2), text, fill=(0, 0, 0, 80), font=font)
    draw.text((tx, ty), text, fill=(255, 255, 255, 255), font=font)

    return img


if __name__ == "__main__":
    icon = create_icon(256)

    # 保存为 PNG
    icon_path = os.path.join(os.path.dirname(__file__), "resources", "icon.png")
    icon.save(icon_path, "PNG")

    # 保存为 ICO
    ico_path = os.path.join(os.path.dirname(__file__), "resources", "icon.ico")
    sizes = [(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
    icons = [icon.resize(s, Image.Resampling.LANCZOS) for s in sizes]
    icons[0].save(ico_path, format='ICO', sizes=sizes, append_images=icons[1:])

    print(f"Icon saved to {icon_path}")
    print(f"ICO saved to {ico_path}")
