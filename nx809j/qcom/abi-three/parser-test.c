int main(void) {
 struct zte_ramdisk_reboot_data d={0};
 char output[128]={0}, lines[2][128]={{0}};
 const char *patterns[]={"OCP Occured: ","Serial Number"};
 int limits[]={1,1};
 char fixture[]="OCP Occured: VDD Status: 1\r\nSerial Number = TEST123\r\n";
 assert(extract_ocp_info(&d,NULL,output,sizeof(output))==-1);
 assert(extract_sn_info(&d,NULL,output,sizeof(output))==-1);
 assert(zte_check_xbl_log_lines(&d,fixture,sizeof(fixture)-1,patterns,2,limits,lines)==0);
 assert(limits[0]==0 && limits[1]==0);
 assert(extract_ocp_info(&d,lines[0],output,sizeof(output))==0);
 assert(!strcmp(output,"VDD "));
 assert(extract_sn_info(&d,lines[1],output,sizeof(output))==0);
 assert(!strcmp(output,"TEST123"));
 assert(extract_sn_info(&d,lines[1],output,4)==-1);
 char bad[]="Serial Number = NO_NEWLINE";
 limits[0]=limits[1]=1;
 assert(zte_check_xbl_log_lines(&d,bad,sizeof(bad)-1,patterns,2,limits,lines)==0);
 assert(limits[0]==1 && limits[1]==1);
 char longline[160]; memset(longline,'x',sizeof(longline));
 memcpy(longline,"Serial Number = ",16); longline[159]='\n';
 assert(zte_check_xbl_log_lines(&d,longline,sizeof(longline),patterns,2,limits,lines)==0);
 assert(limits[1]==1);
 printf("PASS null inputs, bounded destinations, CRLF parsing, missing newline, overlong line\n");
}
