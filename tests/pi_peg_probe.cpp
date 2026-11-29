// Offline control for E92, linked to the same libllama-common as llama-server.
#include "chat.h"
#include "nlohmann/json.hpp"
#include <iostream>

using json = nlohmann::ordered_json;

int main() {
    try {
        const auto data = json::parse(std::cin);
        const auto & req = data.at("request");
        const auto tmpl = common_chat_templates_init(nullptr, data.at("template").get<std::string>());
        common_chat_templates_inputs inputs;
        inputs.messages = common_chat_msgs_parse_oaicompat(common_json::parse(req.at("messages").dump()));
        inputs.tools = common_chat_tools_parse_oaicompat(common_json::parse(req.at("tools").dump()));
        inputs.parallel_tool_calls = common_chat_templates_get_caps(tmpl.get()).at("supports_parallel_tool_calls");
        const auto chat = common_chat_templates_apply(tmpl.get(), inputs);
        common_chat_parser_params params(chat);
        params.parser.load(chat.parser);
        json checks = json::array();
        for (const auto & raw : data.at("outputs")) {
            json row;
            try {
                const auto msg = common_chat_parse(raw.get<std::string>(), false, params);
                row["text"] = msg.content;
                row["calls"] = json::array();
                for (const auto & call : msg.tool_calls) {
                    row["calls"].push_back({{"name",call.name},{"arguments",json::parse(call.arguments)}});
                }
            } catch (const std::exception & e) {
                row["error"] = e.what();
            }
            checks.push_back(row);
        }
        std::cout << json({{"checks",checks},{"prompt",chat.prompt},{"generation_prompt",chat.generation_prompt},
                           {"parser",params.parser.dump(params.parser.root())}}).dump() << '\n';
        return 0;
    } catch (const std::exception & e) {
        std::cerr << e.what() << '\n';
        return 1;
    }
}
