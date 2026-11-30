/* Tile simulator: draws the tile's screens with the exact drawing code the PS4 uses (../tile/draw.h) into PPM pictures.
   ROOM=<vale|kaeden|…> picks the room colour (default kaeden). Writes scan_*.ppm, load_*.ppm, ready_*.ppm, next_*.ppm. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <ft2build.h>
#include FT_FREETYPE_H
struct Color { uint8_t r, g, b; };
extern "C" {
#include "qrcodegen.h"
}
#include "draw.h"
#define FD "../assets/fonts/"
static FT_Library lib;
static FT_Face ld(const char *f, int px, void *) { char p[256]; snprintf(p, sizeof p, FD "%s", f); FT_Face fc; if (FT_New_Face(lib, p, 0, &fc)) return NULL; FT_Set_Pixel_Sizes(fc, 0, px); return fc; }
static void save(const char *fn) { FILE *f = fopen(fn, "wb"); fprintf(f, "P6\n%d %d\n255\n", W, H); for (int i = 0; i < W * H; i++) { uint32_t p = FB[i]; fputc((p >> 16) & 255, f); fputc((p >> 8) & 255, f); fputc(p & 255, f); } fclose(f); }
int main() {
  FT_Init_FreeType(&lib);
  Fonts F; fonts_load(F, ld, NULL);
  TCfg C; cfg_default(&C);
  const char *rm = getenv("ROOM") ? getenv("ROOM") : "kaeden";
  struct { const char *k, *n; Color c; } R[] = { { "vale", "Vale", { 0xE8, 0x43, 0x6A } }, { "kaeden", "Kaeden", { 0x4D, 0xB8, 0x48 } }, { "kai", "Kai", { 0x24, 0xB4, 0x9A } }, { "bella", "Bella", { 0x7A, 0x5B, 0xE0 } },
    { "scarlett", "Scarlett", { 0xF2, 0xC2, 0x1B } }, { "atlas", "Atlas", { 0xE9, 0xE7, 0xEF } }, { "maximillion", "Maximillion", { 0xE0, 0x40, 0x2F } } };
  TScr S; memset(&S, 0, sizeof S); for (auto &r : R) if (!strcmp(r.k, rm)) { strcpy(S.room, r.k); strcpy(S.rname, r.n); S.AC = r.c; }
  strcpy(S.url, "https://book.round2.sg/m?room=kaeden&k=Ab12Cd34&v=2"); strcpy(S.st, "ready");
  uint32_t *BG0 = (uint32_t *)malloc(W * H * 4), *BUF = (uint32_t *)malloc(W * H * 4); FB = BUF; bg_v2(BG0, S.AC);
  char fn[64];
  /* 0.25 – Karen's v5: scan (empty deck), card found, loading (gapped board: room ready, P1 unticked, P2 loading, P3 next), loading with
     no board yet, ready (rows + passport) */
  strcpy(g_mc.pass, getenv("PASS") ? getenv("PASS") : "vale"); strcpy(g_mc.crew, getenv("CREW") ? getenv("CREW") : "Night Owls");
  memcpy(BUF, BG0, W * H * 4); scan_still(F, C, S, 99); scan_live(S, 5, 1); scan_v5(F, C, S, 105, 9); save("v5_1scan.ppm");
  g_mc.scan_t = 100; g_mc.ins_t = 100;
  memcpy(BUF, BG0, W * H * 4); scan_still(F, C, S, 99); scan_live(S, 103, 1); scan_v5(F, C, S, 100.6, 9); save("v5_2drop.ppm");
  memcpy(BUF, BG0, W * H * 4); scan_still(F, C, S, 99); scan_live(S, 103, 1); scan_v5(F, C, S, 103, 9); save("v5_2found.ppm");
  strcpy(S.st, "loading"); S.busy = 1; strcpy(S.crew, "Night Owls"); S.line[0] = 0;
  TRows B; memset(&B, 0, sizeof B); B.bn = 5; const char *cur[] = { "KAEDEN", "Player 1", "Player 2", "Player 3", "Player 4" }, *tg[] = { "KAEDEN", "Player 1", "Aliff", "Jay", "Player 4" };
  for (int i = 0; i < 5; i++) { strcpy(B.bcur[i], cur[i]); strcpy(B.btgt[i], tg[i]); }
  memcpy(B.bst, "dulwu", 5); S.pmode = 1; S.prog = 0.4f; S.rprog = 0.55f; strcpy(S.plab, "1 of 3 profiles ready");
  for (int k = 0; k < 90; k++) { memcpy(BUF, BG0, W * H * 4); load_still(F, C, S, 3); load_v6(F, C, S, B, 10 + k * 0.016, 3.2 + k * 0.016); } save("v5_3load.ppm");
  memcpy(B.bst, "ddlwu", 5); for (int k = 0; k < 90; k++) { memcpy(BUF, BG0, W * H * 4); load_still(F, C, S, 3); load_v6(F, C, S, B, 12 + k * 0.016, 5 + k * 0.016); } save("v5_3load2.ppm");
  { TRows B0; memset(&B0, 0, sizeof B0); memcpy(BUF, BG0, W * H * 4); load_still(F, C, S, 3); load_v6(F, C, S, B0, 10, 3.2); save("v5_3norows.ppm"); }
  S.done = 1; S.busy = 0; memcpy(B.bst, "dddwu", 5); B.bst[3] = 'd';
  memcpy(BUF, BG0, W * H * 4); ready_still(F, C, S, 3); ready_v6(F, C, S, B, 30, 0.9); save("v5_4stamp.ppm");
  memcpy(BUF, BG0, W * H * 4); ready_still(F, C, S, 3); ready_v6(F, C, S, B, 32, 2.5); save("v5_4ready.ppm");
  double tn[] = { 2.5 }; for (int i = 0; i < 1; i++) { memcpy(BUF, BG0, W * H * 4); next_still(F, C, S); next_live(F, C, S, tn[i], 6 - tn[i], 6); save("v5_5next.ppm"); }
  return 0;
}
