/* SPDX-License-Identifier: GPL-2.0-only */
#include <vendor/comdef/zlog_common_base.h>

static unsigned int ss_panic_tag = '9';
static struct zlog_client *q6_client;
static struct zlog_mod_info q6_info = {
	.module_no = ZLOG_MODULE_SUBSYS,
	.name = "Q6V5",
	.device_name = "Q6V5",
	.ic_name = "Q6V5",
	.module_name = "subsys",
};

u8 get_ss_panic_buf_byte(void);
void set_ss_panic_buf_byte(u8 val);

u8 get_ss_panic_buf_byte(void)
{
	return READ_ONCE(ss_panic_tag);
}
EXPORT_SYMBOL(get_ss_panic_buf_byte);

void set_ss_panic_buf_byte(u8 val)
{
	WRITE_ONCE(ss_panic_tag, val);
}
EXPORT_SYMBOL(set_ss_panic_buf_byte);

u8 get_ss_symbol_from_rproc_name(struct qcom_q6v5 *q6v5);

u8 get_ss_symbol_from_rproc_name(struct qcom_q6v5 *q6v5)
{
	const char *name;

	if (!q6v5 || !q6v5->rproc || !q6v5->rproc->name)
		return '9';
	name = q6v5->rproc->name;
	if (strstr(name, "remoteproc-mss"))
		return 'M';
	if (strstr(name, "remoteproc-adsp"))
		return 'A';
	if (strstr(name, "remoteproc-slpi"))
		return 'S';
	if (strstr(name, "remoteproc-cdsp"))
		return 'C';
	if (strstr(name, "remoteproc-spss"))
		return 'E';
	return strstr(name, "remoteproc-soccp") ? 'O' : 'U';
}

static void q6_recovered(struct qcom_q6v5 *q6v5)
{
	u8 symbol = get_ss_symbol_from_rproc_name(q6v5);
	u8 tag = get_ss_panic_buf_byte();

	if (tag == symbol) {
		dev_info(q6v5->dev, "ztedbg clear ss panic tag %x\n", tag);
		set_ss_panic_buf_byte('2');
	} else {
		dev_info(q6v5->dev, "ztedbg skip clear ss panic tag %x %x\n", tag, symbol);
	}
}

static __always_inline void q6_log_reason(struct qcom_q6v5 *q6v5, const char *msg, bool fatal)
{
	struct zlog_client *client = READ_ONCE(q6_client);

	if (!client) {
		if (fatal)
			dev_err(q6v5->dev, "can't report subsys fatal error info to zlog\n");
		else
			dev_err(q6v5->dev, "can't report subsys watchdog info to zlog\n");
		return;
	}
	if (!q6v5->rproc || !q6v5->rproc->name ||
	    !strstr(q6v5->rproc->name, "remoteproc-mss"))
		return;
	if (fatal)
		zlog_client_record(client, "fatal error received: %s\n", msg);
	else
		zlog_client_record(client, "watchdog received: %s\n", msg);
	zlog_client_notify(READ_ONCE(q6_client), ZLOG_SUBSYS_MODEM_CRASH_ERROR_NO);
}
