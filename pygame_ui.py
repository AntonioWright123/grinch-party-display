import pygame
import random
import time
from datetime import datetime

# --- SETTINGS ---
WIDTH, HEIGHT = 1280, 720
GRINCH_GREEN = (49, 163, 41)
MAX_RED = (215, 35, 35)
WHITE = (255, 255, 255)
BLACK = (0, 0, 0)

GUESTS = ["Alice", "Bob", "Charlie", "David", "Eve", "Frank"]

pygame.init()
# Use pygame.FULLSCREEN if you want it to take over the whole TV
screen = pygame.display.set_mode((WIDTH, HEIGHT))
pygame.display.set_caption("Grinch Shot-O-Clock")

# --- LOAD ASSETS ONCE ---
try:
    # Load and scale the background to fit the screen
    raw_bg = pygame.image.load('static/grinchNDog.jpeg')
    BG_IMAGE = pygame.transform.scale(raw_bg, (WIDTH, HEIGHT))
except:
    print("Background image not found, using solid black.")
    BG_IMAGE = None

font_large = pygame.font.SysFont("Arial", 100, bold=True)
font_small = pygame.font.SysFont("Arial", 40)


def draw_dashboard(current_time, chosen_name, timer_text):
    if BG_IMAGE:
        screen.blit(BG_IMAGE, (0, 0))
    else:
        screen.fill(BLACK)

    # 1. Modern Clock (Top Right)
    time_label = font_large.render(current_time, True, GRINCH_GREEN)
    screen.blit(time_label, (WIDTH - time_label.get_width() - 50, 20))

    # 2. Shot Timer (Top Left)
    timer_label = font_small.render(f"Next Shot In: {timer_text}", True, WHITE)
    screen.blit(timer_label, (50, 40))

    # 3. Randomizer Display (Center)
    name_box = pygame.Rect(WIDTH // 4, 300, WIDTH // 2, 200)
    # Drawing a semi-transparent box or a solid one
    pygame.draw.rect(screen, MAX_RED, name_box, border_radius=15)

    name_text = font_large.render(chosen_name, True, WHITE)
    screen.blit(name_text, (WIDTH // 2 - name_text.get_width() // 2, 350))

    instr = font_small.render("Press SPACE to pick a victim!", True, WHITE)
    # Add a black outline or shadow to make it readable over the image
    screen.blit(instr, (WIDTH // 2 - instr.get_width() // 2, 600))


# --- MAIN LOOP ---
running = True
chosen_name = "???"
shot_timer_start = time.time()
shot_interval = 1800

while running:
    now = datetime.now()
    time_str = now.strftime("%I:%M %p")  # 12-hour format for the party

    elapsed = time.time() - shot_timer_start
    remaining = max(0, shot_interval - int(elapsed))
    mins, secs = divmod(remaining, 60)
    timer_str = f"{mins:02d}:{secs:02d}"

    for event in pygame.event.get():
        if event.type == pygame.QUIT:
            running = False
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_SPACE:
                # "Spinning" Animation
                for i in range(15):
                    chosen_name = random.choice(GUESTS)
                    draw_dashboard(time_str, chosen_name, timer_str)
                    pygame.display.flip()
                    pygame.time.delay(50 + (i * 10))  # Slower at the end

    draw_dashboard(time_str, chosen_name, timer_str)
    pygame.display.flip()

pygame.quit()