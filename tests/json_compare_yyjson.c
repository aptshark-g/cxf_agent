#include "json_compare.h"
#include "yyjson.h"
#include <string.h>
static void *allocate(void *ctx,size_t n){return jc_alloc(ctx,n);}
static void *resize(void *ctx,void *p,size_t old,size_t n){(void)old;return jc_realloc(ctx,p,n);}
static void release(void *ctx,void *p){jc_free(ctx,p);}
static int walk(JcOwner *owner,yyjson_val *value,unsigned depth,const char *key,size_t key_len,unsigned index,JcVisit visit,void *ctx){
    if(depth>JC_MAX_DEPTH)return 0;JcEvent e={0,depth,index,key,NULL,key_len,0};
    if(yyjson_is_obj(value)){
        e.type=JC_OBJECT;if(!visit(ctx,&e))return 0;yyjson_obj_iter it=yyjson_obj_iter_with(value);yyjson_val *k;
        while((k=yyjson_obj_iter_next(&it))){JC_ADD(owner,string_decodes,1);JC_ADD(owner,decoded_view_bytes,yyjson_get_len(k));if(!walk(owner,yyjson_obj_iter_get_val(k),depth+1,yyjson_get_str(k),yyjson_get_len(k),0,visit,ctx))return 0;}
        e.type=JC_END;return visit(ctx,&e);
    }
    if(yyjson_is_arr(value)){
        e.type=JC_ARRAY;if(!visit(ctx,&e))return 0;size_t i,max;yyjson_val *child;
        yyjson_arr_foreach(value,i,max,child){if(!walk(owner,child,depth+1,NULL,0,(unsigned)i,visit,ctx))return 0;}
        e.type=JC_END;return visit(ctx,&e);
    }
    if(yyjson_is_str(value)){e.type=JC_STRING;e.data=yyjson_get_str(value);e.len=yyjson_get_len(value);JC_ADD(owner,string_decodes,1);JC_ADD(owner,decoded_view_bytes,e.len);}
    else if(yyjson_is_raw(value)){e.type=JC_NUMBER;e.data=yyjson_get_raw(value);e.len=yyjson_get_len(value);if(!jc_number_valid(e.data,e.len))return 0;}
    else if(yyjson_is_null(value))e.type=JC_NULL;
    else if(yyjson_is_bool(value))e.type=JC_BOOL;
    else return 0;
    return visit(ctx,&e);
}
int jc_yy_walk(JcOwner *owner,const char *input,size_t n,int nested,JcVisit visit,void *ctx){
    (void)nested;yyjson_alc alc={allocate,resize,release,owner};yyjson_read_err err;
    yyjson_doc *doc=yyjson_read_opts((char *)input,n,YYJSON_READ_NUMBER_AS_RAW,&alc,&err);if(!doc)return 0;
    int ok=walk(owner,yyjson_doc_get_root(doc),0,NULL,0,0,visit,ctx);yyjson_doc_free(doc);return ok;
}
