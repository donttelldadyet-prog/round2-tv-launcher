#include <openssl/err.h>
#include <openssl/evp.h>
#include <openssl/ssl.h>
#include <openssl/x509.h>
#undef ERR_put_error
void ERR_put_error(int lib, int func, int reason, const char *file, int line){ (void)func; ERR_new(); ERR_set_debug(file,line,0); ERR_set_error(lib,reason,NULL); }
#undef EVP_MD_size
int EVP_MD_size(const EVP_MD *m){ return EVP_MD_get_size(m); }
#undef EVP_PKEY_size
int EVP_PKEY_size(const EVP_PKEY *k){ return EVP_PKEY_get_size(k); }
#undef EVP_PKEY_bits
int EVP_PKEY_bits(const EVP_PKEY *k){ return EVP_PKEY_get_bits(k); }
#undef EVP_PKEY_base_id
int EVP_PKEY_base_id(const EVP_PKEY *k){ return EVP_PKEY_get_base_id(k); }
#undef EVP_PKEY_id
int EVP_PKEY_id(const EVP_PKEY *k){ return EVP_PKEY_get_id(k); }
#undef EVP_CIPHER_CTX_block_size
int EVP_CIPHER_CTX_block_size(const EVP_CIPHER_CTX *c){ return EVP_CIPHER_CTX_get_block_size(c); }
#undef SSL_get_peer_certificate
X509 *SSL_get_peer_certificate(const SSL *s){ return SSL_get1_peer_certificate(s); }
#undef EVP_MD_CTX_md
const EVP_MD *EVP_MD_CTX_md(const EVP_MD_CTX *c){ return EVP_MD_CTX_get0_md(c); }
