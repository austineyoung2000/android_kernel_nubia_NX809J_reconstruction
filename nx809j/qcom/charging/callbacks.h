// SPDX-License-Identifier: GPL-2.0-only
#ifndef NX_ZTE_CALLBACKS_H
#define NX_ZTE_CALLBACKS_H

struct zte_misc_ops {
	char *node_name;
	int (*set)(const char *val, const void *arg);
	int (*get)(char *buffer, const void *arg);
	void (*free)(void *arg);
	void *arg;
};

int zte_misc_register_callback(struct zte_misc_ops *node_ops, void *arg);
void nx_zte_detach_callbacks(void *owner);
#endif
