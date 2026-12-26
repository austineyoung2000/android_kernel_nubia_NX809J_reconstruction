
#include <assert.h>
#include <stddef.h>
#include <stdio.h>
#include <string.h>
#include <stdlib.h>
#define __used
#define noinline
#define dev_err(...) ((void)0)
#define dev_info(...) ((void)0)
struct zte_ramdisk_reboot_data { int dev; };
static char *strnstr(const char *s,const char *needle,size_t n) {
 size_t l=strlen(needle);
 for (size_t i=0;i<n && s[i]; ++i) {
  if (l<=n-i && !strncmp(s+i,needle,l)) return (char*)s+i;
 }
 return NULL;
}
