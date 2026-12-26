// SPDX-License-Identifier: GPL-2.0-only
#include <pthread.h>
#include <stdatomic.h>
#include <stdbool.h>
#include <callbacks.h>

#define EXPORT_SYMBOL(x)
#define EXPORT_SYMBOL_GPL(x)
#define DEFINE_SPINLOCK(x) pthread_mutex_t x = PTHREAD_MUTEX_INITIALIZER
#define DEFINE_STATIC_SRCU(x) static pthread_rwlock_t x = PTHREAD_RWLOCK_INITIALIZER
#define spin_lock_irqsave(p, flags) do { (flags) = 0; assert(!pthread_mutex_lock(p)); } while (0)
#define spin_unlock_irqrestore(p, flags) do { (void)(flags); assert(!pthread_mutex_unlock(p)); } while (0)
#define srcu_read_lock(p) pthread_rwlock_rdlock(p)
#define srcu_read_unlock(p, i) do { assert(!(i)); assert(!pthread_rwlock_unlock(p)); } while (0)
static atomic_bool waiting;
static void synchronize_srcu(pthread_rwlock_t *p)
{
	atomic_store(&waiting, true);
	assert(!pthread_rwlock_wrlock(p));
	assert(!pthread_rwlock_unlock(p));
}
#include <registry.h>
