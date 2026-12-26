#!/usr/bin/env bash
# Run the staged registration functions and Q6 diagnostics with host mocks.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
z=${1:?Pass the built ZLOG directory}
stage=${2:?Pass the SYSMON build directory}
h=$z/vendor/comdef/zlog_common_base.h
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
{
cat <<'C'
#include <assert.h>
#include <stdbool.h>
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef unsigned char u8;
struct mutex { int held; };
#define mutex_lock(m) assert(++(m)->held == 1)
#define mutex_unlock(m) assert(--(m)->held == 0)
#define pr_info(...)
#define pr_err(...)
#define dev_info(...)
#define dev_err(...)
#define READ_ONCE(x) (x)
#define WRITE_ONCE(x,y) ((x) = (y))
#define EXPORT_SYMBOL(x)
#define set_bit(bit,p) (*(p) |= 1)
static bool fail;
#define kzalloc(n,flags) (fail ? NULL : calloc(1,n))
struct rproc { const char *name; };
struct qcom_q6v5 { struct rproc *rproc; int handover_irq; };
static int disabled;
#define disable_irq(irq) (disabled++)
#define wait_for_completion_timeout(completion,timeout) (timeout)
C
grep -E '^#define (MAX_CLIENT_CNT|ZLOG_(MODULE_SUBSYS|SUBSYS_MODEM_CRASH_ERROR_NO|COMB_ERR_FLAG|CLIENT_NAME_LEN|MAX_(MSG|DEVICE_NAME|IC_NAME|MODULE_NAME)_LEN))[[:space:]]' "$h"
sed -n '/^struct zlog_mod_info {/,/^};/p; /^struct zlog_client {/,/^};/p' "$h"
echo 'static struct { bool init_finished; struct zlog_client client_list[MAX_CLIENT_CNT]; } g_zlog_server;'
sed -n '/^static int zlog_get_free_client_safed/,/^}/p; /^static int zlog_get_already_registered_client/,/^}/p; /^struct zlog_client \*zlog_register_client/,/^}/p' "$z/zlog_common.c"
cat <<'C'
static int records, notifications;
static const char *format;
static void zlog_client_record(struct zlog_client *c, const char *fmt, const char *msg)
{
	assert(c && !strcmp(msg,"reason"));
	format = fmt;
	records++;
}
static void zlog_client_notify(struct zlog_client *c, int code)
{
	assert(c && code == 256 && ++notifications == records);
}
C
sed '/^#include/d' "$here/diagnostics.h"
sed -n '/^int qcom_q6v5_wait_for_start(/,/^}/p' "$stage/drivers/remoteproc/qcom_q6v5.c"
cat <<'C'
int main(void)
{
	const char *names[] = {"mss","adsp","slpi","cdsp","spss","soccp","other"};
	struct rproc rp = {0};
	struct qcom_q6v5 q = {0};
	char buf[64];
	assert(get_ss_panic_buf_byte() == '9');
	assert(get_ss_symbol_from_rproc_name(NULL) == '9');
	assert(get_ss_symbol_from_rproc_name(&q) == '9');
	q.rproc = &rp;
	assert(get_ss_symbol_from_rproc_name(&q) == '9');
	assert(!zlog_register_client(&q6_info));
	g_zlog_server.init_finished = true;
	assert(!zlog_register_client(NULL));
	fail = true;
	assert(!zlog_register_client(&q6_info));
	fail = false;
	q6_client = zlog_register_client(&q6_info);
	assert(q6_client && q6_client->module_no == 8);
	for (int i=0; i<7; i++) {
		snprintf(buf,sizeof(buf),"prefix.remoteproc-%s.suffix",names[i]);
		rp.name = buf;
		u8 symbol = "MASCEOU"[i];
		assert(get_ss_symbol_from_rproc_name(&q) == symbol);
		for (int j=0; j<256; j++) {
			set_ss_panic_buf_byte(j);
			assert(qcom_q6v5_wait_for_start(&q, 0) == -ETIMEDOUT);
			assert(get_ss_panic_buf_byte() == j);
			assert(!qcom_q6v5_wait_for_start(&q, 1));
			assert(get_ss_panic_buf_byte() == (j == symbol ? '2' : j));
		}
		q6_log_reason(&q,"reason",false);
		assert(!strcmp(format,"watchdog received: %s\n") || i);
		q6_log_reason(&q,"reason",true);
		assert(!strcmp(format,"fatal error received: %s\n"));
		assert(records == 2 && notifications == 2);
	}
	rp.name = "remoteproc-mss";
	q6_client = NULL;
	q6_log_reason(&q,"reason",true);
	assert(records == 2 && disabled == 1792);
	struct zlog_mod_info info = q6_info;
	for (int pass=0; pass<2; pass++)
		for (int i=0; i<32; i++) {
			info.module_no = 8+i;
			struct zlog_client *c = zlog_register_client(&info);
			assert(c == &g_zlog_server.client_list[i] && c->client_id == i);
			assert(zlog_register_client(&info) == c);
		}
	info.module_no++;
	assert(!zlog_register_client(&info));
	for (int i=0; i<32; i++) {
		assert(!g_zlog_server.client_list[i].client_lock.held);
		free(g_zlog_server.client_list[i].dump_buff);
	}
	puts("PASS 1792 timeout and recovery pairs, modem routing, 32 duplicate slots, full table and allocation failure");
}
C
} >"$tmp/test.c"
gcc -Wall -Werror -fsanitize=undefined -fno-sanitize-recover=all "$tmp/test.c" -o "$tmp/test"
"$tmp/test"
