// Testa o cerebro local (o mesmo que roda no celular) no computador, sem rede e sem IA.
#include "brain.hpp"
#include <cstdlib>
#include <filesystem>
#include <iostream>
using json = nlohmann::json;

static int failures = 0;
static void expect(const json& r, const std::string& part, const std::string& source = "") {
    std::string text = r["text"];
    if (text.find(part) == std::string::npos || (!source.empty() && r["source"] != source)) {
        std::cerr << "FALHOU: esperado \"" << part << "\" (" << source << "), veio " << r.dump() << "\n";
        ++failures;
    }
}
struct Mind {
    Store store;
    Config cfg;
    Skills skills;
    Brain brain;
    Session s;
    Mind(const std::filesystem::path& db) : store(db), cfg(), skills(store, cfg), brain(store, cfg, skills) { cfg.web.enabled = false; }
    json say(const std::string& t) { return brain.local(s, t); }
};

int main() {
    auto dir = std::filesystem::temp_directory_path() / ("jarvis_core_" + std::to_string(std::rand()));
    std::filesystem::create_directories(dir);
    {
        Mind m(dir / "jarvis.db");
        expect(m.say("Jarvis?"), "À sua disposição.");
        expect(m.say("Meu cachorro se chama Rex"), "Anotei", "memoria");
        expect(m.say("Minha senha do banco é 1234"), "sensível");
        expect(m.say("Qual o nome do meu cachorro?"), "Rex", "memoria");
        expect(m.say("Lembre que meu aniversário é em 12 de março"), "Anotado");
        expect(m.say("O que você sabe sobre aniversário?"), "12 de março");
        expect(m.say("Quanta memória RAM está sendo usada?"), "RAM em uso");
        expect(m.say("ensine: ligue o som => system_ram"), "Aprendi");
        expect(m.say("ligue o som"), "RAM em uso", "aprendizado");
        expect(m.say("errado"), "Desculpe");
        expect(m.say("ligue o som"), "Não entendi");
        json r = m.say("Apague a memória 2");
        if (!r.contains("confirm")) { std::cerr << "FALHOU: apagar deveria pedir confirmação\n"; ++failures; }
        else expect(m.brain.confirm(m.s, r["confirm"]["id"], true), "Apagado");
        expect(m.say("O que você sabe sobre aniversário?"), "Nada encontrado");
    }
    {   // reabre o mesmo banco: o que foi aprendido continua la
        Mind m(dir / "jarvis.db");
        expect(m.say("Qual o nome do meu cachorro?"), "Rex", "memoria");
    }
    std::filesystem::remove_all(dir);
    if (failures) { std::cerr << failures << " falha(s)\n"; return 1; }
    std::cout << "OK cérebro local: fatos, memória, regras, ensino, correção, confirmação e persistência\n";
}
