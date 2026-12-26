// SPDX-License-Identifier: GPL-2.0-only
#ifndef NX_ZTE_CALLBACKS_H
#define NX_ZTE_CALLBACKS_H

struct zte_node_ops {
	const char *name;
	int (*set)(const char *buf, void *priv);
	int (*get)(char *buf, void *priv);
	int (*show)(char *buf, void *priv);
	void *priv;
};

int zte_misc_register_callback(struct zte_node_ops *cb, void *priv);
#endif
