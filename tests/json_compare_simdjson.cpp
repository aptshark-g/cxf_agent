#include "json_compare.h"
#include "simdjson.h"
#include <memory>
#include <cstring>
namespace od=simdjson::ondemand;
struct Slot { std::unique_ptr<od::parser> parser=std::make_unique<od::parser>();char *padding=nullptr;size_t capacity=0; };
struct Native { JcOwner *owner=nullptr;Slot slots[2];~Native(){for(auto &slot:slots)if(slot.padding)jc_free(owner,slot.padding);} };
struct Detach {
    Slot &slot;JcOwner *owner;
    ~Detach(){
        static const char empty[2+simdjson::SIMDJSON_PADDING]={'{','}'};
        try{if(slot.parser&&slot.parser->iterate(simdjson::padded_string_view(empty,2,sizeof empty)).error())slot.parser.reset();}
        catch(...){slot.parser.reset();}
        JC_ADD(owner,detach_parses,1);
    }
};
extern "C" void *jc_simd_create(void){try{return new Native;}catch(...){return nullptr;}}
extern "C" void jc_simd_destroy(void *p){delete static_cast<Native *>(p);}
extern "C" const char *jc_simd_implementation(void){static const std::string name=simdjson::get_active_implementation()->name();return name.c_str();}
static bool walk(JcOwner *owner,od::value value,unsigned depth,const char *key,size_t key_len,unsigned index,JcVisit visit,void *ctx){
    if(depth>JC_MAX_DEPTH)return false;JcEvent e={0,depth,index,key,nullptr,key_len,0};
    auto type=value.type().value();
    if(type==od::json_type::object){
        e.type=JC_OBJECT;if(!visit(ctx,&e))return false;
        for(auto field:value.get_object()){
            auto name=field.unescaped_key().value();JC_ADD(owner,string_decodes,1);JC_ADD(owner,decoded_view_bytes,name.size());
            if(!walk(owner,field.value(),depth+1,name.data(),name.size(),0,visit,ctx))return false;
        }
        e.type=JC_END;return visit(ctx,&e)!=0;
    }
    if(type==od::json_type::array){
        e.type=JC_ARRAY;if(!visit(ctx,&e))return false;unsigned i=0;
        for(auto child:value.get_array())if(!walk(owner,child.value(),depth+1,nullptr,0,i++,visit,ctx))return false;
        e.type=JC_END;return visit(ctx,&e)!=0;
    }
    std::string_view data;
    if(type==od::json_type::string){e.type=JC_STRING;data=value.get_string().value();JC_ADD(owner,string_decodes,1);JC_ADD(owner,decoded_view_bytes,data.size());}
    else if(type==od::json_type::number){e.type=JC_NUMBER;data=value.raw_json_token();while(!data.empty()&&(data.back()==' '||data.back()=='\n'||data.back()=='\r'||data.back()=='\t'))data.remove_suffix(1);if(!jc_number_valid(data.data(),data.size()))return false;}
    else if(type==od::json_type::boolean){e.type=JC_BOOL;(void)value.get_bool().value();}
    else if(type==od::json_type::null){e.type=JC_NULL;if(!value.is_null().value())return false;}
    else return false;
    e.data=data.data();e.len=data.size();return visit(ctx,&e)!=0;
}
extern "C" int jc_simd_walk(JcOwner *owner,const char *input,size_t n,size_t capacity,int nested,JcVisit visit,void *ctx){
    Native *state=static_cast<Native *>(owner->impl);state->owner=owner;Slot &slot=state->slots[nested?1:0];Detach detach{slot,owner};
    if(!input||n>JC_MAX_INPUT)return 0;
    const char *body=input;
    try{
        if(!slot.parser)slot.parser=std::make_unique<od::parser>();
        if(capacity<n+simdjson::SIMDJSON_PADDING){
            if(slot.capacity<n+simdjson::SIMDJSON_PADDING){if(slot.padding)jc_free(owner,slot.padding);slot.padding=static_cast<char *>(jc_alloc(owner,n+simdjson::SIMDJSON_PADDING));slot.capacity=slot.padding?n+simdjson::SIMDJSON_PADDING:0;}
            if(!slot.padding)return 0;std::memcpy(slot.padding,input,n);std::memset(slot.padding+n,0,simdjson::SIMDJSON_PADDING);JC_ADD(owner,padding_copy_bytes,n);body=slot.padding;
        }
        bool ok=false;
        {
            auto doc=slot.parser->iterate(simdjson::padded_string_view(body,n,n+simdjson::SIMDJSON_PADDING)).value();
            if(doc.type().value()!=od::json_type::object)return 0;
            JcEvent e={JC_OBJECT,0,0,nullptr,nullptr,0,0};if(!visit(ctx,&e))return 0;
            ok=true;
            for(auto field:doc.get_object()){
                auto key=field.unescaped_key().value();JC_ADD(owner,string_decodes,1);JC_ADD(owner,decoded_view_bytes,key.size());
                if(!walk(owner,field.value(),1,key.data(),key.size(),0,visit,ctx)){ok=false;break;}
            }
            if(ok){e.type=JC_END;ok=visit(ctx,&e)&&doc.at_end();}
        }
        return ok;
    }catch(...){return 0;}
}
