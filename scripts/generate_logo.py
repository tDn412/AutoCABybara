import os
from PIL import Image, ImageDraw, ImageFont

FONTS_DIR = "/usr/share/fonts/truetype/liberation"
FONT_BOLD = os.path.join(FONTS_DIR, "LiberationSans-Bold.ttf")
FONT_REG = os.path.join(FONTS_DIR, "LiberationSans-Regular.ttf")

OUT_DIR = "/home/tu/Documents/AutoCAB/cloud-impact-lab/app/static/images"
os.makedirs(OUT_DIR, exist_ok=True)

def create_viettel_logo():
    # Logo 1: Red logo on transparent background
    w, h = 600, 160
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    
    f_main = ImageFont.truetype(FONT_BOLD, 72)
    f_sub = ImageFont.truetype(FONT_BOLD, 22)
    
    # Viettel Red
    c_red = (238, 0, 51, 255)
    c_navy = (11, 25, 44, 255)
    
    # Draw "viettel"
    d.text((20, 25), "viettel", font=f_main, fill=c_red)
    
    # Draw pill badge for "NETWORKS"
    d.rounded_rectangle([255, 52, 420, 88], radius=8, fill=c_navy)
    d.text((268, 58), "NETWORKS", font=f_sub, fill=(255, 255, 255, 255))
    
    # Subtitle line
    f_tag = ImageFont.truetype(FONT_REG, 15)
    d.text((22, 115), "TỔNG CÔNG TY MẠNG LƯỚI VIETTEL", font=f_tag, fill=(108, 117, 125, 255))
    
    out_path = os.path.join(OUT_DIR, "viettel_logo.png")
    img.save(out_path, "PNG")
    print(f"Saved: {out_path}")
    
    # Logo 2: White logo for dark backgrounds
    img_w = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d_w = ImageDraw.Draw(img_w)
    d_w.text((20, 25), "viettel", font=f_main, fill=(255, 255, 255, 255))
    d_w.rounded_rectangle([255, 52, 420, 88], radius=8, fill=c_red)
    d_w.text((268, 58), "NETWORKS", font=f_sub, fill=(255, 255, 255, 255))
    d_w.text((22, 115), "TỔNG CÔNG TY MẠNG LƯỚI VIETTEL", font=f_tag, fill=(200, 210, 225, 255))
    
    out_w_path = os.path.join(OUT_DIR, "viettel_logo_white.png")
    img_w.save(out_w_path, "PNG")
    print(f"Saved: {out_w_path}")

if __name__ == "__main__":
    create_viettel_logo()
