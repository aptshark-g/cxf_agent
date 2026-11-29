#include "agent_json.h"
#include <stdio.h>
#include <string.h>
static unsigned checks, failures;
#define CHECK(x) do { checks++; if (!(x)) { failures++; printf("FAIL line %u: %s\n", __LINE__, #x); } } while (0)
static const char good[] = "{\"choices\":[{\"message\":{\"role\":\"assistant\",\"content\":\"hello\"}}]}";
static const char call[] = "{\"choices\":[{\"message\":{\"tool_calls\":[{\"function\":{\"name\":\"fs.read\",\"arguments\":\"{\\\"args\\\":\\\"unit.c\\\"}\"}}]}}]}";
static void batch_oom(void) {
    char json[4096],out[4096],before[4096];
    int used=snprintf(json,sizeof json,"{\"choices\":[{\"message\":{\"tool_calls\":[");
    for (unsigned i=0;i<8;i++) used+=snprintf(json+used,sizeof json-(size_t)used,
        "%s{\"function\":{\"name\":\"fs.read\",\"arguments\":\"{\\\"args\\\":\\\"unit.c\\\"}\"}}",i?",":"");
    used+=snprintf(json+used,sizeof json-(size_t)used,"]}}]}");
    uint32_t n,count;
    agent_json_test_reset(-1);
    CHECK(agent_llm_actions_from_response(json,(uint32_t)used,out,sizeof out,&n,&count)==CXF_OK&&count==8);
    unsigned allocations=(unsigned)agent_json_test_stats().allocations;
    CHECK(allocations>=16&&!agent_json_test_stats().live_bytes);
    memset(before,0x5a,sizeof before);
    for(unsigned i=0;i<allocations;i++) {
        agent_json_test_reset((int)i);memcpy(out,before,sizeof out);n=count=99;
        CHECK(agent_llm_actions_from_response(json,(uint32_t)used,out,sizeof out,&n,&count)==CXF_ERR_NOMEM);
        CHECK(!n&&!count&&!memcmp(out,before,sizeof out));
        CHECK(!agent_json_test_stats().live_bytes);
        agent_json_test_reset(-1);
        CHECK(agent_llm_actions_from_response(call,sizeof call-1,out,sizeof out,&n,&count)==CXF_OK&&count==1);
        CHECK(!agent_json_test_stats().live_bytes);
    }
    printf("8-call OOM points=%u\n",allocations);
}
int main(void) {
    char out[1024], before[1024]; uint32_t n, count; bool present; AgentToolCall tool;
    const char *bad[] = {
        "{\"choices\":[{\"message\":{\"content\":\"hello\"}}],\"late\":\"\\q\"}",
        "{\"metadata\":\"\xc0\xaf\",\"choices\":[{\"message\":{\"content\":\"hello\"}}]}",
        "{\"choices\":[{\"message\":{\"content\":\"hello\"}}]}{}",
        "{\"choices\":[{\"message\":{\"content\":\"hello\",\"content\":\"other\"}}]}",
        "{\"choices\":[{\"message\":{\"content\":\"hello\"}}]",
        "{\"choices\":[{\"message\":{\"role\":\"user\",\"content\":\"hello\"}}]}"
    };
    memset(before, 0x5a, sizeof before);
    for (unsigned i=0; i<sizeof bad/sizeof bad[0]; i++) {
        memcpy(out,before,sizeof out); n=count=99;
        CHECK(agent_llm_actions_from_response(bad[i],(uint32_t)strlen(bad[i]),out,sizeof out,&n,&count)!=CXF_OK);
        CHECK(!n&&!count&&!memcmp(out,before,sizeof out));
        n=99; CHECK(agent_llm_parse_response(bad[i],(uint32_t)strlen(bad[i]),out,sizeof out,&n)!=CXF_OK);
        CHECK(!n&&!memcmp(out,before,sizeof out));
        n=99; CHECK(agent_llm_parse_text_only(bad[i],(uint32_t)strlen(bad[i]),out,sizeof out,&n)!=CXF_OK);
        CHECK(!n&&!memcmp(out,before,sizeof out));
        present=true; CHECK(agent_llm_parse_tool_call(bad[i],(uint32_t)strlen(bad[i]),&tool,&present)!=CXF_OK);
        CHECK(!present&&!tool.name[0]&&!tool.args_len);
        CHECK(agent_llm_actions_from_response(call,sizeof call-1,out,sizeof out,&n,&count)==CXF_OK&&count==1);
        CHECK(agent_json_test_stats().live_bytes==0);
    }
    memcpy(out,before,sizeof out); n=count=99;
    CHECK(agent_llm_actions_from_response(call,sizeof call-1,out,4,&n,&count)==CXF_ERR_FULL);
    CHECK(!n&&!count&&!memcmp(out,before,sizeof out));
    n=99; CHECK(agent_llm_actions_from_response("",65537,out,sizeof out,&n,&count)==CXF_ERR_RANGE);
    CHECK(!n&&!count);
    /* Failure at every successful allocation index; no leaked root/argument DOM. */
    agent_json_test_reset(-1);
    CHECK(agent_llm_actions_from_response(call,sizeof call-1,out,sizeof out,&n,&count)==CXF_OK);
    unsigned allocations=(unsigned)agent_json_test_stats().allocations;
    CHECK(allocations>=2);
    for (unsigned i=0; i<allocations; i++) {
        agent_json_test_reset((int)i); memcpy(out,before,sizeof out); n=count=99;
        CHECK(agent_llm_actions_from_response(call,sizeof call-1,out,sizeof out,&n,&count)==CXF_ERR_NOMEM);
        CHECK(!n&&!count&&!memcmp(out,before,sizeof out));
        CHECK(!agent_json_test_stats().live_bytes);
        agent_json_test_reset(-1);
        CHECK(agent_llm_actions_from_response(good,sizeof good-1,out,sizeof out,&n,&count)==CXF_OK&&count==1);
        CHECK(!agent_json_test_stats().live_bytes);
    }
    agent_json_test_reset(0); n=99; memcpy(out,before,sizeof out);
    CHECK(agent_llm_parse_response(good,sizeof good-1,out,sizeof out,&n)==CXF_ERR_NOMEM);
    CHECK(!n&&!memcmp(out,before,sizeof out));
    agent_json_test_reset(-1);
    CHECK(agent_llm_parse_text_only(good,sizeof good-1,out,sizeof out,&n)==CXF_OK&&n==5);
    batch_oom();
    printf("json default: %u assertions, %u failures; single-call OOM points=%u\n",checks,failures,allocations);
    return failures?1:0;
}
