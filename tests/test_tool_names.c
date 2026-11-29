#include "agent_llm.h"
#include "agent_action.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
static unsigned checks;
#define CHECK(x) do { assert(x); checks++; } while (0)
static AgentToolSpec specs[] = {
    {"fs.read", "Read; fs.read stays data", "path", "text"},
    {"fs.edit", "Edit", "path/version", "status"},
    {"test.run", "Test", "empty", "exit"},
    {"task.segment", "Segment", "steps", "states"}
};
static uint32_t call(char *out, const char *name, const char *args) {
    return agent_act_encode(AGENT_ACT_CALL,name,(uint32_t)strlen(name),args,(uint32_t)strlen(args),out,4096);
}
int main(void) {
    AgentToolNames names={0},other={0};
    CHECK(agent_llm_tool_names_init(&names,specs,4)==CXF_OK);
    const char *wire[]={"fs_read","fs_edit","test_run","task_segment"};
    for(unsigned i=0;i<4;i++) {
        CHECK(!strcmp(names.entries[i].wire,wire[i]));
        CHECK(!strcmp(agent_llm_tool_internal(&names,wire[i],(uint32_t)strlen(wire[i])),specs[i].name));
        CHECK(!strcmp(agent_llm_tool_wire(&names,specs[i].name,(uint32_t)strlen(specs[i].name)),wire[i]));
        CHECK(!strcmp(agent_llm_tool_internal(&names,specs[i].name,(uint32_t)strlen(specs[i].name)),specs[i].name));
    }
    CHECK(!agent_llm_tool_internal(&names,"fs_write_apply",14));
    AgentToolNames before=names;
    const char *bad[]={"",".a","a.","a..b","a/b","a b","a\n","工具","a\""};
    for(unsigned i=0;i<sizeof bad/sizeof *bad;i++) {
        AgentToolSpec s={bad[i],0,0,0};
        CHECK(agent_llm_tool_names_init(&names,&s,1)==CXF_ERR_FORMAT);
        CHECK(!memcmp(&before,&names,sizeof names));
    }
    AgentToolSpec conflict[]={{"a.b",0,0,0},{"a_b",0,0,0}};
    CHECK(agent_llm_tool_names_init(&names,conflict,2)==CXF_ERR_FORMAT);
    conflict[1].name="a.b";
    CHECK(agent_llm_tool_names_init(&names,conflict,2)==CXF_ERR_FORMAT);
    CHECK(!memcmp(&before,&names,sizeof names));
    char edge[65];memset(edge,'a',63);edge[63]=0;AgentToolSpec s={edge,0,0,0};
    CHECK(agent_llm_tool_names_init(&other,&s,1)==CXF_OK);
    edge[63]='a';edge[64]=0;
    CHECK(agent_llm_tool_names_init(&names,&s,1)==CXF_ERR_FORMAT);
    CHECK(!memcmp(&before,&names,sizeof names));
    s.name="A_1-b.c";CHECK(agent_llm_tool_names_init(&other,&s,1)==CXF_OK);
    CHECK(!strcmp(other.entries[0].wire,"A_1-b_c"));
    AgentToolSpec many[17];char ids[17][12];
    for(unsigned i=0;i<17;i++){snprintf(ids[i],sizeof ids[i],"tool.%u",i);many[i]=(AgentToolSpec){ids[i],0,0,0};}
    CHECK(agent_llm_tool_names_init(&other,many,16)==CXF_OK&&other.count==16);
    CHECK(agent_llm_tool_names_init(&names,many,17)==CXF_ERR_FULL);
    CHECK(agent_llm_tool_names_init(NULL,specs,4)==CXF_ERR_RANGE);
    CHECK(agent_llm_tool_names_init(&names,NULL,1)==CXF_ERR_RANGE);
    CHECK(!memcmp(&before,&names,sizeof names));
    s.name="fs_read";CHECK(agent_llm_tool_names_init(&other,&s,1)==CXF_OK);
    CHECK(!strcmp(agent_llm_tool_internal(&other,"fs_read",7),"fs_read"));
    CHECK(!agent_llm_tool_internal(&other,"fs.read",7));
    char rendered[8192],again[8192],legacy[8192];
    uint32_t n=agent_llm_render_tools_named(specs,4,&names,rendered,sizeof rendered);
    CHECK(n&&n<sizeof rendered);
    CHECK(agent_llm_render_tools_named(specs,4,&names,again,sizeof again)==n&&!memcmp(rendered,again,n));
    CHECK(strstr(rendered,"\"name\":\"fs_read\""));
    CHECK(strstr(rendered,"fs.read stays data"));
    CHECK(agent_llm_render_tools_named(specs,4,&names,NULL,0)==n);
    CHECK(agent_llm_render_tools_named(specs,4,&names,again,8)==n);
    CHECK(!agent_llm_render_tools_named(specs,3,&names,again,sizeof again));
    CHECK(!agent_llm_render_tools_named(specs,4,NULL,again,sizeof again));
    AgentToolSpec wrong[4];memcpy(wrong,specs,sizeof wrong);wrong[1]=specs[0];
    CHECK(!agent_llm_render_tools_named(wrong,4,&names,again,sizeof again));
    CHECK(agent_llm_render_tools(specs,4,legacy,sizeof legacy)&&strstr(legacy,"\"name\":\"fs.read\""));
    char actions[4096],original[4096];
    uint32_t len=call(actions,"fs_read","fs.read\n中文");
    len+=call(actions+len,"fs.edit","old args");len+=call(actions+len,"fs_write_apply","unknown");
    memcpy(original,actions,len);CHECK(agent_llm_map_actions(&names,actions,len)==CXF_OK);
    AgentAct a;CHECK(agent_act_decode(actions,len,&a));
    CHECK(a.cap_len==7&&!memcmp(a.cap,"fs.read",7));
    CHECK(a.args_len==strlen("fs.read\n中文")&&!memcmp(a.args,"fs.read\n中文",a.args_len));
    uint32_t off=agent_act_bytes(&a);CHECK(!memcmp(actions+off,original+off,len-off));
    len=call(actions,"fs_read","valid");actions[len++]=(char)0xff;memcpy(original,actions,len);
    CHECK(agent_llm_map_actions(&names,actions,len)==CXF_ERR_FORMAT);
    CHECK(!memcmp(actions,original,len));CHECK(agent_llm_map_actions(NULL,actions,len)==CXF_ERR_RANGE);
    const char response[]="{\"choices\":[{\"message\":{\"tool_calls\":[{\"function\":{\"name\":\"fs_read\",\"arguments\":\"{\\\"args\\\":\\\"input.txt\\\"}\"}}]}}]}";
    uint32_t count=0;
    CHECK(agent_llm_actions_from_response(response,sizeof response-1,actions,sizeof actions,&len,&count)==CXF_OK&&count==1);
    CHECK(agent_act_decode(actions,len,&a)&&!memcmp(a.cap,"fs_read",7));
    CHECK(agent_llm_map_actions(&names,actions,len)==CXF_OK);
    CHECK(agent_act_decode(actions,len,&a)&&!memcmp(a.cap,"fs.read",7));
    AgentLlmCfg cfg={0};strcpy(cfg.model,"fixture");
    const char log[]="question\n#call fs.read 7\nfs.read\n#result fs.read 7B\nfs.read\n";
    n=agent_llm_build_request(&cfg,log,sizeof log-1,legacy,sizeof legacy);
    CHECK(n&&strstr(legacy,"\"name\":\"fs.read\""));cfg.tool_names=&names;
    n=agent_llm_build_request(&cfg,log,sizeof log-1,rendered,sizeof rendered);
    CHECK(n&&strstr(rendered,"\"name\":\"fs_read\""));CHECK(strstr(rendered,"\"content\":\"fs.read\""));
    CHECK(strstr(rendered,"\\\"args\\\":\\\"fs.read\\\""));
    CHECK(agent_llm_build_request(&cfg,log,sizeof log-1,again,sizeof again)==n&&!memcmp(rendered,again,n));
    const char unknown[]="q\n#call other.tool 0\n\n#fail 1 other.tool dep\n";
    CHECK(agent_llm_build_request(&cfg,unknown,sizeof unknown-1,rendered,sizeof rendered)&&strstr(rendered,"\"name\":\"other_tool\""));
    cfg.tool_names=NULL;n=agent_llm_build_request(&cfg,"hello",5,legacy,sizeof legacy);cfg.tool_names=&names;
    CHECK(agent_llm_build_request(&cfg,"hello",5,rendered,sizeof rendered)==n&&!memcmp(legacy,rendered,n));
    CHECK(!strstr(rendered,"defer_loading")&&!strstr(rendered,"tool_search")&&!strstr(rendered,"additional_tools"));
    CHECK(agent_llm_tool_names_init(&other,NULL,0)==CXF_OK&&other.count==0);
    CHECK(agent_llm_render_tools_named(NULL,0,&other,rendered,sizeof rendered)==2&&!strcmp(rendered,"[]"));
    printf("tool names: %u assertions passed; eager catalog, legacy and mapped names\n",checks);return 0;
}
