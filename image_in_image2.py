import cv2
import numpy as np
import math
from PIL import Image, ImageEnhance

# Use standard cv2 for reading/writing
def Read_image(image_path):
    return cv2.imread(image_path)

def Write_image(image_path, image):
    cv2.imwrite(image_path, image)

def resize_image(image_path, output_path, width, height):
    image = Read_image(image_path)
    if image is None: # Handle case where backup reads fail
         return 
    resized_image = cv2.resize(image, (width, height))
    Write_image(output_path, resized_image)

def enhance_image(image_path, output_path, sharpness=2.5, contrast=1, brightness=1):
    try:
        img = Image.open(image_path)
        img = ImageEnhance.Sharpness(img).enhance(sharpness)
        img = ImageEnhance.Contrast(img).enhance(contrast)
        img = ImageEnhance.Brightness(img).enhance(brightness)
        img.save(output_path)
    except Exception as e:
        print(f"Enhance failed: {e}")

# --- Core Steganography Logic (Optimized) ---

def Triggering_Level(cover_path, secret_path):
    cover = Read_image(cover_path)
    secret = Read_image(secret_path)
    
    # Calculate ratio of pixels
    cover_pixels = cover.shape[0] * cover.shape[1]
    secret_pixels = secret.shape[0] * secret.shape[1]
    
    ratio = cover_pixels / secret_pixels
    
    # Determine Level (bits per channel to use) based on logic from original code
    # Original logic map:
    # ratio >= 8 -> Level 1 (1 bit per channel)
    # 4 <= ratio < 8 -> Level 2
    # 2 <= ratio < 4 -> Level 4
    # ratio < 2 -> Level 8
    
    if ratio >= 8:
        return 1
    elif ratio >= 4:
        return 2
    elif ratio >= 2:
        return 4
    else:
        return 8

def Encode_im_im(cover_path, secret_path, output_path, Level):
    cover = Read_image(cover_path)
    secret = Read_image(secret_path)
    
    # Flatten both images to (N, 3) for easier processing
    h_c, w_c, _ = cover.shape
    h_s, w_s, _ = secret.shape
    
    # Calculate numbers (chunks per secret pixel)
    # If Level=2, we need 8/2 = 4 chunks per secret byte.
    chunks_per_byte = 8 // Level
    
    # Needs resizing check? Original code 'numbers' calculation was:
    # numbers = int(numbers/Level) where numbers came from secret size? 
    # Wait, original passed 'secret_paths' which was Bitted_Matrix.
    
    # Vectorized approach:
    # 1. Expand secret bits.
    # We need to split each 8-bit channel of secret into 'chunks_per_byte' parts of 'Level' bits.
    
    # Reshape secret to list of bytes
    secret_flat = secret.reshape(-1) # (H*W*3,)
    
    # We need to extract bits. 
    # Example Level=2. Chunks=4.
    # Byte: 76543210
    # Chunk0: 76 (shifted >> 6)
    # Chunk1: 54 (shifted >> 4) & 3
    # ...
    
    extracted_chunks = []
    for i in range(chunks_per_byte):
        shift = 8 - (Level * (i + 1))
        mask = (1 << Level) - 1
        chunk = (secret_flat >> shift) & mask
        extracted_chunks.append(chunk)
        
    # Interleave chunks: Ch0_pix0, Ch1_pix0, ..., Ch0_pix1...
    # Original code: Combiner logic was complex.
    # It seems it distributed chunks sequentially across cover pixels.
    # i.e., CoverPixel[0] gets Chunk0 of SecretPixel[0]
    # CoverPixel[1] gets Chunk1 of SecretPixel[0]
    # ...
    
    # Stack chunks and transpose to interleave
    # shape: (chunks, num_pixels*3) -> (num_pixels*3, chunks) -> flatten
    payload = np.stack(extracted_chunks, axis=1).reshape(-1)
    
    # Payload now contains the 'Level'-bit chunks to embed into cover bytes.
    # Length of payload = secret_pixels * 3 * chunks_per_byte
    
    # Prepare Cover
    cover_flat = cover.reshape(-1)
    
    # Check capacity
    if len(payload) > len(cover_flat):
        # Should not happen if validation passed, but safety:
        payload = payload[:len(cover_flat)]
        
    # Embed
    # Clear LSBs of cover
    # Create mask: e.g. Level=2 -> 11 (3). Mask = 11111100 (252).
    # ~3 is -4 in Python. We need 252.
    mask_val = 0xFF & ~((1 << Level) - 1)
    
    # Ensure cover_flat is mutable and same type
    # NumPy & operator with negative number on uint8 might cause issues or check bounds
    cover_flat[:len(payload)] &= mask_val
    
    # Add payload
    cover_flat[:len(payload)] |= payload.astype(np.uint8)
    
    # Reshape back to image
    stego = cover_flat.reshape((h_c, w_c, 3))
    Write_image(output_path, stego)
    
    # Return magic values needed for decode: [chunks_per_byte, h_s, w_s, 3]
    return [chunks_per_byte, h_s, w_s, 3]

def DECode_lsb(stego_path, output_path, secret_size, l, x):
    # secret_size: [numbers, height, width, color]
    chunks_per_byte, h_s, w_s, c_s = secret_size
    
    # Determine Level from 'x' (which is the Level passed to Encode)
    # The original code's signature passed 'x' as Level?
    # Original: Level = int(8/x). Wait, if x=2 (Level), then this is 4?
    # In Start_Encode: 
    # x is returned as 2, 4, or 8.
    # And passed to DECode_lsb.
    # In original DECode_lsb: Level = int(8/x).
    # If x=2 (Level used for encoding), new Level=4?
    
    # Let's trace Original Start_Encode:
    # code, l = Level_encode(..., 2) -> passes 2 to Encode_im_im.
    # Encode_im_im uses Level=2 directly.
    # Then DECode_lsb is called with x=2.
    # DECode_lsb calculates Level = int(8/x) = 4.
    # And uses deMasking_factor = (0xFF >> (8-Level)).
    # If Level=4, (0xFF >> 4) = 0x0F.
    # This seems to IMPLY x was NOT Level, but 'numbers' (chunks)?
    # BUT in Encode_im_im: Level is the argument.
    
    # Wait, let's look at Triggering_Level in original:
    # Returns 1, 2, 4, 8.
    # Level_encode calls Encode_im_im(..., Level).
    
    # Confusingly, Start_Encode calls Level_encode(..., 2).
    # So Level is forced to 2? No, `x` arg.
    # Level_encode:
    # Level = Triggering_Level(...) -> l
    # Level = int(8/x) -> Overwrites Level!
    # If passing x=2, Level becomes 4.
    # Then Encode_im_im is called with Level=4.
    
    # So 'x' in Start_Encode is "chunks per byte"?
    # If x=2, Level=4 (4 bits/pixel). Capacity = High.
    # If x=8, Level=1 (1 bit/pixel). Capacity = Low.
    
    # My Triggering_Level logic above returned 'Level' (bits per pixel).
    # I should align with "bits per pixel" (Level).
    
    # Let's assume 'x' passed to DECode_lsb is "chunks per byte".
    # And 'Level' (bits per pixel) = 8 / x.
    
    try:
        Level = int(8/x)
        if Level == 0: Level = 1 # Safety
    except ZeroDivisionError:
        Level = 1
        
    stego = Read_image(stego_path)
    stego_flat = stego.reshape(-1)
    
    # Calculate total payload length
    total_payload_len = h_s * w_s * c_s * x # x is chunks_per_byte
    
    if total_payload_len > len(stego_flat):
        # Error?
        total_payload_len = len(stego_flat)
        
    # Extract payload
    # mask: bottom Level bits
    mask = (1 << Level) - 1
    extracted_bits = stego_flat[:total_payload_len] & mask
    
    # Reconstruct
    # We have 'x' chunks. We need to reassemble bytes.
    # Reshape to (chunks, total_bytes) -> Transpose to (total_bytes, chunks) is WRONG
    # The encoding interleaved them: Byte0_Chunk0, Byte0_Chunk1...
    # So we reshape to (total_bytes, chunks)
    
    num_bytes = h_s * w_s * c_s
    # Ensure divisible
    limit = num_bytes * x
    extracted_bits = extracted_bits[:limit]
    
    chunks = extracted_bits.reshape((num_bytes, x))
    
    # Reassemble
    secret_flat = np.zeros(num_bytes, dtype=np.uint8)
    
    for i in range(x):
        # Chunk i corresponds to which shift?
        # i=0 was encoded first.
        # Encode loop: shift = 8 - (Level * (i+1))
        shift = 8 - (Level * (i + 1))
        val = chunks[:, i] << shift
        secret_flat |= val
        
    # Reshape
    secret = secret_flat.reshape((h_s, w_s, c_s))
    
    # Resize/Enhance output
    # Original: Reconstruct -> Write -> Resize -> Enhance
    # We skip Reconstruct intermediate
    
    # Resize target size calculates:
    # math.sqrt(l*x/8). l is original triggering level?
    # Note: I'll just save it as is first, then resize.
    
    # Write temp first to allow resize function to read it (to match legacy API)
    Write_image(output_path, secret)
    
    # Resize logic from original was weirdly specific about scaling
    # resize_image(output_path,output_path, int(width*math.sqrt(l*x/8)), int(height*math.sqrt(l*x/8)))
    # We will trust the original resizing math if needed, but 'secret' already has the dimensions h_s, w_s.
    # The original was likely resizing 'recombined' which might have been flattened or weird.
    # Since I reconstruct to h_s, w_s directly, I might not need to resize?
    # BUT, if original input was resized DOWN before encoding, we might want to scale UP?
    # Level_encode: resize_image(secret... temp_path, scaled_down)
    # So yes, we need to respect that scale.
    
    # Use h_s/w_s which are the SCALED DOWN dimensions.
    # We want to restore original? 
    # Actually, secret_size passed in is [numbers, height, width] of the EMBEDDED (scaled down) image.
    # The resize at the end of DECode attempts to scale back up?
    # math.sqrt(l*x/8). If l=1, x=8 -> sqrt(1). No change.
    # If l=4, x=2 -> sqrt(1). No change.
    
    # Wait, 'l' is from Triggering_Level. 'x' is chunks.
    # I will replicate the resize just in case.
    target_w = int(w_s * math.sqrt(l * x / 8))
    target_h = int(h_s * math.sqrt(l * x / 8))
    
    if target_w != w_s:
         resize_image(output_path, output_path, target_w, target_h)
         
    enhance_image(output_path, output_path)


# --- Wrappers matching original API ---

def Validating_image(cover_path, secret_path):
    cover = Read_image(cover_path)
    secret = Read_image(secret_path)
    
    # 3* because we might need capacity? original used 3*w, 3*h which is 9x area.
    # Optimistic resizing.
    if cover.size < secret.size:
        print("Cover too small, resizing...")
        resize_image(cover_path, cover_path, secret.shape[1]*3, secret.shape[0]*3)

def calculate_psnr_im_im(img1_path, img2_path):
    img1 = cv2.imread(img1_path)
    img2 = cv2.imread(img2_path)
    if img1 is None or img2 is None: return 0
    if img1.shape != img2.shape:
        img1 = cv2.resize(img1, (img2.shape[1], img2.shape[0]))
    mse = np.mean((img1 - img2)**2)
    if mse == 0: return 100
    return 20 * np.log10(255.0 / np.sqrt(mse))

def hamming_distance(img1_path, img2_path):
    img1 = cv2.imread(img1_path)
    img2 = cv2.imread(img2_path)
    if img1 is None or img2 is None: return 0
    if img1.shape != img2.shape:
        img2 = cv2.resize(img2, (img1.shape[1], img1.shape[0]))
    return np.count_nonzero(img1 != img2)

def Start_Encode(cover_path, secret_path, output_path, temp_path='temp.png', random_path='random.png'):
    Validating_image(cover_path, secret_path)
    
    # The 3-pass logic:
    # 4 chunks (Level=2)
    # 2 chunks (Level=4)
    # 1 chunk  (Level=8)
    # x represents 'chunks per byte'.
    # Level = 8/x.
    
    # We simulate the scaling and embedding to check hamming distance
    
    configs = [2, 4, 8] # chunks per byte
    scores = {}
    results = {} # store secret info
    
    best_x = 8
    best_ham = float('inf')
    
    # Original code triggered level 'l' once.
    l = Triggering_Level(cover_path, secret_path) # e.g., 4 (ratio)
    
    for x in configs:
        # Simulate encode
        # 1. Scale secret
        # Scale factor: sqrt(l * x / 8)? 
        # Original: int(secret_image.shape[1]/math.sqrt(l*x/8))
        secret_orig = Read_image(secret_path)
        scale = math.sqrt(l * x / 8)
        
        # If scale < 1, we downscale secret.
        new_w = int(secret_orig.shape[1] / scale)
        new_h = int(secret_orig.shape[0] / scale)
        
        if new_w <= 0 or new_h <= 0: continue
        
        # Write temp scaled secret
        temp_scaled = "temp_scaled.png"
        resize_image(secret_path, temp_scaled, new_w, new_h)
        
        # Encode
        # Level for Encode = 8/x
        Level = int(8/x)
        info = Encode_im_im(cover_path, temp_scaled, "temp_stego.png", Level)
        
        # Decode to check quality
        DECode_lsb("temp_stego.png", "temp_decoded.png", info, l, x)
        
        # Check Hamming
        ham = hamming_distance(secret_path, "temp_decoded.png")
        if ham < best_ham:
            best_ham = ham
            best_x = x
            
    # Final Encode with best X
    x = best_x
    secret_orig = Read_image(secret_path)
    scale = math.sqrt(l * x / 8)
    new_w = int(secret_orig.shape[1] / scale)
    new_h = int(secret_orig.shape[0] / scale)
    
    temp_scaled = "temp_final_secret.png"
    resize_image(secret_path, temp_scaled, new_w, new_h)
    
    Level = int(8/x)
    info = Encode_im_im(cover_path, temp_scaled, output_path, Level)
    
    # Clean up temps if needed
    
    return info, l, x
