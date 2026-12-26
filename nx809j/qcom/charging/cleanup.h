// SPDX-License-Identifier: GPL-2.0-only
/* Called by the probe worker on rollback, or after it has been joined. */
static void policy_stop_attempt(struct charger_policy *policy)
{
	smp_store_release(&policy->ready, false);
	if (policy->notifier_live) {
		power_supply_unreg_notifier(&policy->nb);
		policy->notifier_live = false;
	}
	if (policy->callbacks_live) {
		nx_zte_detach_callbacks(policy);
		policy->callbacks_live = false;
	}
	if (policy->policy_psy) {
		/* The supply is devres-managed and may outlive remove(). */
		mutex_lock(&policy_data_lock);
		policy->policy_psy->drv_data = NULL;
		mutex_unlock(&policy_data_lock);
		synchronize_srcu(&policy_readers);
	}
	if (policy->timeout_wq) {
		/* An already running timeout can rearm the alarm. Drain both ends. */
		alarm_cancel(&policy->timeout_alarm);
		cancel_delayed_work_sync(&policy->timeout_work);
		alarm_cancel(&policy->timeout_alarm);
		destroy_workqueue(policy->timeout_wq);
		policy->timeout_wq = NULL;
	}
	policy->policy_psy = NULL;
	if (policy->ws) {
		wakeup_source_unregister(policy->ws);
		policy->ws = NULL;
	}
}

static void policy_stop(struct charger_policy *policy)
{
	WRITE_ONCE(policy->stopping, true);
	if (policy->probe_wq) {
		cancel_delayed_work_sync(&policy->probe_work);
		destroy_workqueue(policy->probe_wq);
		policy->probe_wq = NULL;
	}
	policy_stop_attempt(policy);
}
