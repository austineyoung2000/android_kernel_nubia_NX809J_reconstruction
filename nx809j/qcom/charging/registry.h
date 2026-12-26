// SPDX-License-Identifier: GPL-2.0-only
/* Slot names never change. Copy under lock, then allow sleeping callbacks. */
static DEFINE_SPINLOCK(node_lock);
DEFINE_STATIC_SRCU(node_readers);

static struct zte_misc_ops *find_node(const char *name)
{
	int i;

	if (name && *name)
		for (i = 0; i < NODE_OPS_COUNT; i++)
			if (!strcmp(node_ops_list[i].node_name, name))
				return &node_ops_list[i];
	return NULL;
}

int zte_misc_register_callback(struct zte_misc_ops *node_ops, void *arg)
{
	struct zte_misc_ops *slot;
	unsigned long flags;
	int ret = 0;

	if (!node_ops || !(slot = find_node(node_ops->node_name)))
		return -EINVAL;
	spin_lock_irqsave(&node_lock, flags);
	if (slot->set || slot->get || slot->free || slot->arg) {
		ret = -EFAULT;
	} else {
		slot->arg = arg ? arg : node_ops->arg;
		slot->get = node_ops->get;
		slot->set = node_ops->set;
		slot->free = node_ops->free;
	}
	spin_unlock_irqrestore(&node_lock, flags);
	return ret;
}
EXPORT_SYMBOL(zte_misc_register_callback);

/* Call from process context, outside callbacks. The caller owns the context.
 * Only detach its own entries and wait for any copies already in use.
 */
void nx_zte_detach_callbacks(void *owner)
{
	unsigned long flags;
	int i;

	if (!owner)
		return;
	spin_lock_irqsave(&node_lock, flags);
	for (i = 0; i < NODE_OPS_COUNT; i++) {
		struct zte_misc_ops *slot = &node_ops_list[i];

		if (slot->arg != owner)
			continue;
		slot->get = NULL;
		slot->set = NULL;
		slot->free = NULL;
		slot->arg = NULL;
	}
	spin_unlock_irqrestore(&node_lock, flags);
	synchronize_srcu(&node_readers);
}
EXPORT_SYMBOL_GPL(nx_zte_detach_callbacks);

static int node_call(const char *name, const char *input, char *output)
{
	struct zte_misc_ops *slot = find_node(name);
	struct zte_misc_ops ops;
	unsigned long flags;
	int idx, ret = -EPERM;

	if (!slot)
		return -EINVAL;
	idx = srcu_read_lock(&node_readers);
	spin_lock_irqsave(&node_lock, flags);
	ops = *slot;
	spin_unlock_irqrestore(&node_lock, flags);
	if (output && ops.get)
		ret = ops.get(output, ops.arg);
	else if (input && ops.set)
		ret = ops.set(input, ops.arg);
	srcu_read_unlock(&node_readers, idx);
	return ret;
}
