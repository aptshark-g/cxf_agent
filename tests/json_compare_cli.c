#include "json_compare.h"
#include <stdlib.h>
static JcOwner *owner;
static void finish(void){jc_destroy(owner);owner=NULL;}
#ifndef JC_CLI_BACKEND
#define JC_CLI_BACKEND 0
#endif
cxf_result agent_llm_actions_from_response(const char *json,uint32_t n,char *out,uint32_t cap,uint32_t *written,uint32_t *count){
    if(!owner){owner=jc_create(JC_CLI_BACKEND);if(!owner)return CXF_ERR_NOMEM;atexit(finish);}
    return jc_actions(owner,json,n,n,out,cap,written,count);
}
