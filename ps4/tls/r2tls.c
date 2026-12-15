/* Round2 PS4: small HTTPS client on mbedTLS (TLS 1.2) with the Mozilla root certificates built in.
   GPL-3.0 / Apache-2.0 (mbedTLS). */
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <stdlib.h>
#include <strings.h>
#include <errno.h>
#include <fcntl.h>
#include <netdb.h>
#include <netinet/in.h>
#include <arpa/inet.h>
#include <sys/select.h>
#include <sys/socket.h>
#include <sys/time.h>
#include <time.h>
#include <unistd.h>

#include "mbedtls/ctr_drbg.h"
#include "mbedtls/entropy.h"
#include "mbedtls/error.h"
#include "mbedtls/net_sockets.h"
#include "mbedtls/ssl.h"
#include "mbedtls/x509_crt.h"

#include "r2tls.h"

/* 1.1.166 (owner 15 Dec 2026, Kai: after the new router went in the PS4's clock read 1 Jan, and every check-in failed with
   "certificate: The certificate validity starts in the future" for two days although internet and the engine answered).
   mbedTLS checks a certificate's dates against the PS4's own clock. When that clock is clearly wrong (before R2_SANE_TIME)
   only the DATE checks are skipped – the chain (signed by a known root) and the name (round2-book…) are still checked. */
#define R2_SANE_TIME 1793000000LL   /* 26 Oct 2026: a PS4 clock before this is wrong (power cut, battery) */
unsigned r2tls_clock_skips;         /* how many certificates were let through on dates alone (for the log) */
int r2tls_clock_wrong(void) { return (long long)time(NULL) < R2_SANE_TIME; }
static int r2_verify_cb(void *p, mbedtls_x509_crt *crt, int depth, uint32_t *flags) {
  (void)p; (void)crt; (void)depth;
  const uint32_t dates = MBEDTLS_X509_BADCERT_FUTURE | MBEDTLS_X509_BADCERT_EXPIRED;
  if ((*flags & dates) && r2tls_clock_wrong()) { *flags &= ~dates; r2tls_clock_skips++; }
  return 0;
}

extern const char r2_ca_pem[];
int sceRandomGetRandomNumber(uint8_t *buf, size_t size);

/* entropy for mbedTLS: the PS4's hardware random number generator (max 64 bytes per call) */
int mbedtls_hardware_poll(void *data, unsigned char *output, size_t len, size_t *olen) {
  (void)data;
  size_t done = 0;
  while (done < len) {
    size_t n = len - done > 64 ? 64 : len - done;
    if (sceRandomGetRandomNumber(output + done, n)) break;
    done += n;
  }
  *olen = done;
  return done ? 0 : MBEDTLS_ERR_ENTROPY_SOURCE_FAILED;
}

unsigned long long r2tls_last_bytes = 0;
/* 1.1.69 (19 Nov, speed-up step 1): timings of each request's parts, kept in memory by the helper (weak = no-op elsewhere) */
__attribute__((weak)) void r2_timing(const char *name, double secs) { (void)name; (void)secs; }
static mbedtls_x509_crt cacert;
static int ca_ready = 0;
/* 1.1.71 (speed-up): remember the last TLS session and offer it next time – the engine (Cloudflare) can then skip the
   expensive key exchange + certificate check (a "resumed" handshake). If it declines, a normal handshake happens. */
static mbedtls_ssl_session r2_sess; static int r2_sess_ok; static char r2_sess_host[96];

/* 1.1.15 (16 Nov): every network step has a time limit. Bella (16 Nov morning) and Max (2:12pm update) had a helper that
   was alive but stuck – most likely a connect or send that never came back on weak Wi-Fi. Reads already stop after 15 s
   (mbedtls read timeout); now the connect gives up after 10 s per address and sends after 20 s. */
#define R2_CONNECT_S 10
/* 1.1.42 (17 Nov 2:37pm: Vale's helper froze for good in 'read' while downloading an update; Atlas + Bella went quiet the
   same minutes): the handshake and read loops retried on "not ready, try again" with no overall limit. Now: no new data for
   R2_STALL_S -> give up. And the socket in use is visible to the helper's watchdog, which can cut it loose. */
#define R2_STALL_S 30
volatile int r2tls_fd = -1;
static double r2_mono(void) { struct timespec ts; clock_gettime(CLOCK_MONOTONIC, &ts); return ts.tv_sec + ts.tv_nsec / 1e9; }
#define R2_SEND_S 20
static int r2_connect(mbedtls_net_context *net, const char *host, const char *port, int quiet) { /* 1.1.112: quiet = the check-in thread – leaves the main loop's step label alone */
  /* 1.1.16: remember the last good address of each host in /data/round2/addr-<host>.txt and use it when the name can't be
     looked up or comes back blocked (0.0.0.0) – so a bad blocker setting can't cut the helper off from the engine.
     1.1.26: the lookup itself is r2dns_lookup (our own question to the DNS servers, a few seconds at most) – getaddrinfo
     had no time limit and was the one step that could still stand still for good. */
  char cpath[200], cached[64] = "", found[64] = "";
  snprintf(cpath, sizeof cpath, "/data/round2/addr-%s.txt", host);
  for (char *c = cpath + 18; *c; c++) if (!((*c >= 'a' && *c <= 'z') || (*c >= '0' && *c <= '9') || *c == '.' || *c == '-' || *c == '/')) *c = '_';
  { FILE *cf = fopen(cpath, "r"); if (cf) { if (!fgets(cached, sizeof cached, cf)) cached[0] = 0; fclose(cf); cached[strcspn(cached, "\r\n")] = 0; } }
  if (!quiet) r2_where("lookup", 1);
  if (r2dns_lookup(host, found, sizeof found)) found[0] = 0;
  if (!found[0] && !cached[0]) return MBEDTLS_ERR_NET_UNKNOWN_HOST;
  int ret = MBEDTLS_ERR_NET_CONNECT_FAILED;
  if (!quiet) r2_where("connect", 1);
  for (int k = 0; k < 2; k++) {
    const char *ip = k == 0 ? found : cached;
    if (!ip[0] || (k == 1 && !strcmp(found, cached))) continue;
    struct sockaddr_in sa; memset(&sa, 0, sizeof sa);
    sa.sin_family = AF_INET; sa.sin_port = htons((unsigned short)atoi_safe(port));
    if (inet_pton(AF_INET, ip, &sa.sin_addr) != 1) continue;
    int fd = socket(AF_INET, SOCK_STREAM, 0);
    if (fd < 0) { ret = MBEDTLS_ERR_NET_SOCKET_FAILED; continue; }
    int fl = fcntl(fd, F_GETFL, 0);
    fcntl(fd, F_SETFL, fl | O_NONBLOCK);
    int ok = connect(fd, (struct sockaddr *)&sa, sizeof sa) == 0;
    if (!ok && errno == EINPROGRESS) {
      fd_set wf; FD_ZERO(&wf); FD_SET(fd, &wf);
      struct timeval tv = { R2_CONNECT_S, 0 };
      int e = 0; socklen_t el = sizeof e;
      ok = select(fd + 1, 0, &wf, 0, &tv) > 0 && !getsockopt(fd, SOL_SOCKET, SO_ERROR, &e, &el) && !e;
    }
    if (!ok) { close(fd); continue; }
    fcntl(fd, F_SETFL, fl & ~O_NONBLOCK);
    struct timeval st = { R2_SEND_S, 0 };
    setsockopt(fd, SOL_SOCKET, SO_SNDTIMEO, &st, sizeof st);
    setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &st, sizeof st);
    net->fd = fd;
    ret = 0;
    if (strcmp(ip, cached)) { FILE *cf = fopen(cpath, "w"); if (cf) { fputs(ip, cf); fclose(cf); } }
    break;
  }
  return ret;
}

/* 1.1.112 (owner 20 Nov 7:06am: "does the helper get busy … and get stuck hence unable to respond … or reach the engine?" – yes, it
   is one loop): quiet = a request from the separate check-in thread while the loop is busy. It must not touch what the loop's
   own request uses: the step label (watchdog + slow.log), the socket the watchdog may cut, the remembered TLS session, timings. */
/* 1.1.120 (20 Nov 8:30pm, tile 0.08 stuck at 4,193,7xx of 6,619,136 bytes on Kaeden: the reply buffer doubles 4 MB -> 8 MB and
   that realloc failed, so the rest was counted but not kept): a download can go straight to a file instead (r2tls_fetch_file). */
static FILE *g_sink; static size_t g_sink_n; static int g_sink_chunked;
static int tls_go(const char *host, const char *method, const char *path, const char *headers, const char *body,
                  size_t blen, char **rbuf, size_t *rlen, size_t max, char *err, size_t errlen, int quiet) {
  int ret, status = -1, offered = 0, hs_ok = 0;
  mbedtls_net_context net;
  mbedtls_ssl_context ssl;
  mbedtls_ssl_config conf;
  mbedtls_entropy_context ent;
  mbedtls_ctr_drbg_context drbg;
  if (err && errlen) err[0] = 0;
  *rbuf = 0;
  *rlen = 0;
  /* 1.1.113 (owner 20 Nov 7:32am "make every job write its own name"): remember the step label the request started in (a job's
     name) and put it back afterwards – before, the label stayed on "read" for the rest of a long job, so slow.log said "stuck in
     'read'" when the helper was really busy with the job (found 20 Nov 7:24am). */
  char prev_step[48]; snprintf(prev_step, sizeof prev_step, "%s", quiet ? "" : r2_where_now());
  { static const char *netst[] = { "lookup", "connect", "handshake", "send", "read", 0 };
    for (int q = 0; netst[q]; q++) if (!strcmp(prev_step, netst[q])) { snprintf(prev_step, sizeof prev_step, "after network"); break; } }

  if (!ca_ready) {
    mbedtls_x509_crt_init(&cacert);
    ret = mbedtls_x509_crt_parse(&cacert, (const unsigned char *)r2_ca_pem, strlen(r2_ca_pem) + 1);
    if (ret < 0) { snprintf(err, errlen, "certificates: -0x%04x", -ret); return -1; }
    ca_ready = 1;
  }
  mbedtls_net_init(&net);
  mbedtls_ssl_init(&ssl);
  mbedtls_ssl_config_init(&conf);
  mbedtls_entropy_init(&ent);
  mbedtls_ctr_drbg_init(&drbg);

  double tg0 = r2_mono();
  if ((ret = mbedtls_ctr_drbg_seed(&drbg, mbedtls_entropy_func, &ent, (const unsigned char *)"round2", 6))) goto fail;
  if (!quiet) r2_timing("tls: rng seed", r2_mono() - tg0);
  double tc0 = r2_mono();
  if ((ret = r2_connect(&net, host, "443", quiet))) goto fail;
  if (!quiet) r2_timing("tls: dns+connect", r2_mono() - tc0);
  if ((ret = mbedtls_ssl_config_defaults(&conf, MBEDTLS_SSL_IS_CLIENT, MBEDTLS_SSL_TRANSPORT_STREAM,
                                         MBEDTLS_SSL_PRESET_DEFAULT))) goto fail;
  mbedtls_ssl_conf_authmode(&conf, MBEDTLS_SSL_VERIFY_REQUIRED);
  mbedtls_ssl_conf_ca_chain(&conf, &cacert, NULL);
  mbedtls_ssl_conf_verify(&conf, r2_verify_cb, NULL);   /* 1.1.166: a clock that is clearly wrong skips only the date checks */
  mbedtls_ssl_conf_rng(&conf, mbedtls_ctr_drbg_random, &drbg);
  mbedtls_ssl_conf_read_timeout(&conf, 15000);
  if ((ret = mbedtls_ssl_setup(&ssl, &conf))) goto fail;
  if ((ret = mbedtls_ssl_set_hostname(&ssl, host))) goto fail;
  if (!quiet && r2_sess_ok && !strcmp(r2_sess_host, host) && !mbedtls_ssl_set_session(&ssl, &r2_sess)) offered = 1;
  mbedtls_ssl_set_bio(&ssl, &net, mbedtls_net_send, NULL, mbedtls_net_recv_timeout);
  if (!quiet) { r2_where("handshake", 1); r2tls_fd = net.fd; }
  double hs0 = r2_mono();
  int hs_done = 0;
  while ((ret = mbedtls_ssl_handshake(&ssl))) {
    if ((ret == MBEDTLS_ERR_SSL_WANT_READ || ret == MBEDTLS_ERR_SSL_WANT_WRITE) && r2_mono() - hs0 > R2_STALL_S) { snprintf(err, errlen, "handshake stalled %d s", R2_STALL_S); goto done; }
    if (ret != MBEDTLS_ERR_SSL_WANT_READ && ret != MBEDTLS_ERR_SSL_WANT_WRITE) {
      uint32_t flags = mbedtls_ssl_get_verify_result(&ssl);
      if (flags && flags != (uint32_t)-1) {
        char vb[256];
        mbedtls_x509_crt_verify_info(vb, sizeof vb, "", flags);
        snprintf(err, errlen, "certificate: %s", vb);
        goto done;
      }
      goto fail;
    }
  }

  hs_ok = 1;
  if (!hs_done && !quiet) { hs_done = 1; r2_timing(offered ? "tls: handshake (session offered)" : "tls: handshake (full)", r2_mono() - hs0); }
  if (!quiet) { if (r2_sess_ok) mbedtls_ssl_session_free(&r2_sess); mbedtls_ssl_session_init(&r2_sess);
    r2_sess_ok = !mbedtls_ssl_get_session(&ssl, &r2_sess); if (r2_sess_ok) snprintf(r2_sess_host, sizeof r2_sess_host, "%s", host); }
  double rq0 = r2_mono();
  {
    char req[1024];
    int n = snprintf(req, sizeof req,
                     "%s %s HTTP/1.1\r\nHost: %s\r\nUser-Agent: Round2PS4\r\nConnection: close\r\n%s"
                     "Content-Length: %zu\r\n\r\n",
                     method, path, host, headers ? headers : "", body ? blen : 0);
    if (!quiet) r2_where("send", 1);
    if ((ret = mbedtls_ssl_write(&ssl, (const unsigned char *)req, n)) < 0) goto fail;
    size_t sent = 0;
    while (body && sent < blen) {
      ret = mbedtls_ssl_write(&ssl, (const unsigned char *)body + sent, blen - sent);
      if (ret < 0) goto fail;
      sent += ret;
    }
  }

  {
    size_t got = 0, cap = 65536;
    char *resp = malloc(cap + 1);
    static unsigned char scratch[16384];
    r2tls_last_bytes = 0;
    if (!quiet) r2_where("read", 1);
    double lastp = r2_mono();
    int hdr_done = 0;
    for (;;) {
      if (g_sink) {   /* 1.1.120: headers into resp, the body straight into the file */
        ret = hdr_done ? mbedtls_ssl_read(&ssl, scratch, sizeof scratch) : (resp && got < cap ? mbedtls_ssl_read(&ssl, (unsigned char *)resp + got, cap - got) : -1);
        if (ret == MBEDTLS_ERR_SSL_WANT_READ || ret == MBEDTLS_ERR_SSL_WANT_WRITE) {
          if (r2_mono() - lastp > R2_STALL_S) { if (err && errlen) snprintf(err, errlen, "no data for %d s", R2_STALL_S); break; }
          usleep(20000); continue; }
        if (ret <= 0) break;
        lastp = r2_mono(); r2tls_last_bytes += ret;
        if (hdr_done) { if (fwrite(scratch, 1, ret, g_sink) != (size_t)ret) break; g_sink_n += ret; continue; }
        got += ret; resp[got] = 0;
        char *e = strstr(resp, "\r\n\r\n");
        if (e) { size_t h = e + 4 - resp, extra = got - h; if (strstr(resp, "chunked") && strstr(resp, "chunked") < e) g_sink_chunked = 1;
          if (extra && fwrite(resp + h, 1, extra, g_sink) != extra) break; g_sink_n += extra; got = h; resp[got] = 0; hdr_done = 1; }
        continue;
      }
      if (resp && got == cap && cap < max) { size_t nc = cap * 2 > max ? max : cap * 2; char *x = realloc(resp, nc + 1); if (x) { resp = x; cap = nc; } }
      int room = resp && got < cap;
      ret = room ? mbedtls_ssl_read(&ssl, (unsigned char *)resp + got, cap - got)
                 : mbedtls_ssl_read(&ssl, scratch, sizeof scratch); /* past max: keep counting, don't keep */
      if (ret == MBEDTLS_ERR_SSL_WANT_READ || ret == MBEDTLS_ERR_SSL_WANT_WRITE) {
        if (r2_mono() - lastp > R2_STALL_S) { if (err && errlen) snprintf(err, errlen, "no data for %d s", R2_STALL_S); break; }
        usleep(20000); continue;
      }
      if (ret <= 0) break;
      lastp = r2_mono();
      if (room) got += ret;
      r2tls_last_bytes += ret;
    }
    if (resp) resp[got] = 0;
    if (resp && got > 12 && !strncmp(resp, "HTTP/1.", 7)) status = atoi_safe(resp + 9);
    *rbuf = resp;
    *rlen = got;
  }
  if (!quiet) { r2_timing("tls: send+answer", r2_mono() - rq0); r2_timing("tls: whole request", r2_mono() - tg0); }
  goto done;

fail:
  if (err && errlen) {
    char eb[128];
    mbedtls_strerror(ret, eb, sizeof eb);
    snprintf(err, errlen, "-0x%04x %s", -ret, eb);
  }
done:
  if (offered && !hs_ok) r2_sess_ok = 0; /* 1.1.71: a session that failed is not offered again */
  if (!quiet) r2tls_fd = -1;
  if (!quiet && prev_step[0]) r2_where(prev_step, 0); /* 1.1.113 */
  mbedtls_ssl_close_notify(&ssl);
  mbedtls_net_free(&net);
  mbedtls_ssl_free(&ssl);
  mbedtls_ssl_config_free(&conf);
  mbedtls_ctr_drbg_free(&drbg);
  mbedtls_entropy_free(&ent);
  return status;
}


/* 1.1.112: the same, for the check-in thread – no step label, no watchdog socket, no shared session, no net-fail note */
int r2tls_request_quiet(const char *host, const char *method, const char *path, const char *headers, const char *body,
                        size_t blen, char *out, size_t outlen, char *err, size_t errlen) {
  char *r = 0; size_t n = 0;
  if (out && outlen) out[0] = 0;
  int st = tls_go(host, method, path, headers, body, blen, &r, &n, 16384, err, errlen, 1);
  if (r) { char *b = strstr(r, "\r\n\r\n"); if (out && outlen) snprintf(out, outlen, "%s", b ? b + 4 : r); free(r); }
  return st;
}
/* text replies (small): body copied into out as a string */
int r2tls_request(const char *host, const char *method, const char *path, const char *headers, const char *body,
                  size_t blen, char *out, size_t outlen, char *err, size_t errlen) {
  char *r = 0;
  size_t n = 0;
  if (out && outlen) out[0] = 0;
  int st = tls_go(host, method, path, headers, body, blen, &r, &n, 65536, err, errlen, 0);
  r2_netnote(path, st, err);
  if (r) {
    char *b = strstr(r, "\r\n\r\n");
    if (out && outlen) snprintf(out, outlen, "%s", b ? b + 4 : r);
    free(r);
  }
  return st;
}

static int hdr_has(const char *h, size_t hl, const char *name, const char *val) { /* case-insensitive "Name: ...val..." */
  size_t nl = strlen(name);
  for (size_t i = 0; i + nl < hl; i++) {
    if ((i == 0 || h[i - 1] == '\n') && !strncasecmp(h + i, name, nl) && h[i + nl] == ':') {
      const char *e = memchr(h + i, '\n', hl - i);
      size_t ll = e ? (size_t)(e - (h + i)) : hl - i;
      for (size_t k = 0; k + strlen(val) <= ll; k++) if (!strncasecmp(h + i + k, val, strlen(val))) return 1;
      return 0;
    }
  }
  return 0;
}

/* 1.1.120: download the reply body straight into the file f (no size limit, no big memory). Returns the HTTP status; *len = body
   bytes written. Chunked replies are refused (-2) - the engine sends sizes for files. */
int r2tls_fetch_file(const char *host, const char *method, const char *path, const char *headers, const char *body, size_t blen,
                     FILE *f, size_t *len, char *err, size_t errlen) {
  char *r = 0; size_t n = 0; g_sink = f; g_sink_n = 0; g_sink_chunked = 0;
  int st = tls_go(host, method, path, headers, body, blen, &r, &n, 65536, err, errlen, 0);
  g_sink = 0; free(r); *len = g_sink_n;
  if (g_sink_chunked) { if (err) snprintf(err, errlen, "chunked reply - not supported for a file"); return -2; }
  return st;
}
/* binary download (e.g. a new helper): *data = malloc'd body (chunked replies decoded), *len its size. Caller frees. */
int r2tls_fetch(const char *host, const char *method, const char *path, const char *headers, const char *body, size_t blen,
                unsigned char **data, size_t *len, size_t max, char *err, size_t errlen) {
  char *r = 0;
  size_t n = 0;
  *data = 0;
  *len = 0;
  int st = tls_go(host, method, path, headers, body, blen, &r, &n, max + 65536, err, errlen, 0);
  if (!r) return st;
  char *b = 0;
  for (size_t i = 0; i + 3 < n; i++) if (!memcmp(r + i, "\r\n\r\n", 4)) { b = r + i + 4; break; }
  if (!b) { free(r); if (err) snprintf(err, errlen, "no reply body"); return -1; }
  size_t hl = b - r, bl = n - hl;
  if (hdr_has(r, hl, "Transfer-Encoding", "chunked")) { /* decode in place */
    size_t in = 0, o = 0;
    while (in < bl) {
      size_t sz = 0;
      while (in < bl && b[in] != '\r') {
        char c = b[in++];
        int v = c >= '0' && c <= '9' ? c - '0' : c >= 'a' && c <= 'f' ? c - 'a' + 10 : c >= 'A' && c <= 'F' ? c - 'A' + 10 : -1;
        if (v < 0) { while (in < bl && b[in] != '\r') in++; break; } /* chunk extensions */
        sz = sz * 16 + v;
      }
      in += 2;
      if (!sz || in + sz > bl) break;
      memmove(b + o, b + in, sz);
      o += sz;
      in += sz + 2;
    }
    bl = o;
  }
  if (bl > max) { free(r); if (err) snprintf(err, errlen, "too big"); return -1; }
  unsigned char *d = malloc(bl ? bl : 1);
  if (!d) { free(r); if (err) snprintf(err, errlen, "no memory"); return -1; }
  memcpy(d, b, bl);
  free(r);
  *data = d;
  *len = bl;
  return st;
}

int atoi_safe(const char *s) {
  int v = 0;
  while (*s >= '0' && *s <= '9') v = v * 10 + (*s++ - '0');
  return v;
}
