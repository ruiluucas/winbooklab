import * as $protobuf from "protobufjs";
import Long = require("long");
/** Namespace winbook. */
export namespace winbook {

    /** Namespace v1. */
    namespace v1 {

        /** Properties of an Envelope. */
        interface IEnvelope {

            /** Envelope versao */
            versao?: (number|null);

            /** Envelope sequencia */
            sequencia?: (number|Long|null);

            /** Envelope tsEnvioNs */
            tsEnvioNs?: (number|Long|null);

            /** Envelope estado */
            estado?: (winbook.v1.IEstado|null);

            /** Envelope ack */
            ack?: (winbook.v1.IAck|null);

            /** Envelope erro */
            erro?: (winbook.v1.IErroMsg|null);

            /** Envelope pong */
            pong?: (winbook.v1.IPong|null);
        }

        /** Represents an Envelope. */
        class Envelope implements IEnvelope {

            /**
             * Constructs a new Envelope.
             * @param [properties] Properties to set
             */
            constructor(properties?: winbook.v1.IEnvelope);

            /** Envelope versao. */
            public versao: number;

            /** Envelope sequencia. */
            public sequencia: (number|Long);

            /** Envelope tsEnvioNs. */
            public tsEnvioNs: (number|Long);

            /** Envelope estado. */
            public estado?: (winbook.v1.IEstado|null);

            /** Envelope ack. */
            public ack?: (winbook.v1.IAck|null);

            /** Envelope erro. */
            public erro?: (winbook.v1.IErroMsg|null);

            /** Envelope pong. */
            public pong?: (winbook.v1.IPong|null);

            /** Envelope corpo. */
            public corpo?: ("estado"|"ack"|"erro"|"pong");

            /**
             * Creates a new Envelope instance using the specified properties.
             * @param [properties] Properties to set
             * @returns Envelope instance
             */
            public static create(properties?: winbook.v1.IEnvelope): winbook.v1.Envelope;

            /**
             * Encodes the specified Envelope message. Does not implicitly {@link winbook.v1.Envelope.verify|verify} messages.
             * @param message Envelope message or plain object to encode
             * @param [writer] Writer to encode to
             * @returns Writer
             */
            public static encode(message: winbook.v1.IEnvelope, writer?: $protobuf.Writer): $protobuf.Writer;

            /**
             * Encodes the specified Envelope message, length delimited. Does not implicitly {@link winbook.v1.Envelope.verify|verify} messages.
             * @param message Envelope message or plain object to encode
             * @param [writer] Writer to encode to
             * @returns Writer
             */
            public static encodeDelimited(message: winbook.v1.IEnvelope, writer?: $protobuf.Writer): $protobuf.Writer;

            /**
             * Decodes an Envelope message from the specified reader or buffer.
             * @param reader Reader or buffer to decode from
             * @param [length] Message length if known beforehand
             * @returns Envelope
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            public static decode(reader: ($protobuf.Reader|Uint8Array), length?: number): winbook.v1.Envelope;

            /**
             * Decodes an Envelope message from the specified reader or buffer, length delimited.
             * @param reader Reader or buffer to decode from
             * @returns Envelope
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            public static decodeDelimited(reader: ($protobuf.Reader|Uint8Array)): winbook.v1.Envelope;

            /**
             * Verifies an Envelope message.
             * @param message Plain object to verify
             * @returns `null` if valid, otherwise the reason why it is not
             */
            public static verify(message: { [k: string]: any }): (string|null);

            /**
             * Creates an Envelope message from a plain object. Also converts values to their respective internal types.
             * @param object Plain object
             * @returns Envelope
             */
            public static fromObject(object: { [k: string]: any }): winbook.v1.Envelope;

            /**
             * Creates a plain object from an Envelope message. Also converts values to other types if specified.
             * @param message Envelope
             * @param [options] Conversion options
             * @returns Plain object
             */
            public static toObject(message: winbook.v1.Envelope, options?: $protobuf.IConversionOptions): { [k: string]: any };

            /**
             * Converts this Envelope to JSON.
             * @returns JSON object
             */
            public toJSON(): { [k: string]: any };

            /**
             * Gets the default type url for Envelope
             * @param [typeUrlPrefix] your custom typeUrlPrefix(default "type.googleapis.com")
             * @returns The default type url
             */
            public static getTypeUrl(typeUrlPrefix?: string): string;
        }

        /** Properties of an Estado. */
        interface IEstado {

            /** Estado ts */
            ts?: (number|null);

            /** Estado mid */
            mid?: (number|null);

            /** Estado bid */
            bid?: (number|null);

            /** Estado ask */
            ask?: (number|null);

            /** Estado spread */
            spread?: (number|null);

            /** Estado ladder */
            ladder?: (winbook.v1.INivel[]|null);

            /** Estado zonas */
            zonas?: (winbook.v1.IZona[]|null);

            /** Estado pernadas */
            pernadas?: (number|null);

            /** Estado pernadaMediana */
            pernadaMediana?: (number|null);

            /** Estado alvo */
            alvo?: (number|null);

            /** Estado stop */
            stop?: (number|null);

            /** Estado posicao */
            posicao?: (winbook.v1.IPosicao|null);

            /** Estado trades */
            trades?: (winbook.v1.ITrade[]|null);

            /** Estado stats */
            stats?: (winbook.v1.IStats|null);

            /** Estado sigma */
            sigma?: (number|null);

            /** Estado ponte */
            ponte?: (boolean|null);

            /** Estado ponteEstado */
            ponteEstado?: (string|null);

            /** Estado ativo */
            ativo?: (boolean|null);

            /** Estado modo */
            modo?: (string|null);

            /** Estado ponteErro */
            ponteErro?: (string|null);

            /** Estado agressaoCompra */
            agressaoCompra?: (number|Long|null);

            /** Estado agressaoVenda */
            agressaoVenda?: (number|Long|null);

            /** Estado volAgressivoCompra */
            volAgressivoCompra?: (number|null);

            /** Estado volAgressivoVenda */
            volAgressivoVenda?: (number|null);

            /** Estado volPorSegundo */
            volPorSegundo?: (winbook.v1.IVolumeSegundo[]|null);

            /** Estado coleta */
            coleta?: (winbook.v1.IColeta|null);

            /** Estado arquivo */
            arquivo?: (winbook.v1.IArquivo|null);

            /** Estado motor */
            motor?: (winbook.v1.IMotor|null);

            /** Estado microestrutura */
            microestrutura?: (winbook.v1.IMicroestrutura|null);

            /** Estado erro */
            erro?: (string|null);

            /** Estado risco */
            risco?: (winbook.v1.IRisco|null);

            /** Estado semDadoS */
            semDadoS?: (number|null);
        }

        /** Represents an Estado. */
        class Estado implements IEstado {

            /**
             * Constructs a new Estado.
             * @param [properties] Properties to set
             */
            constructor(properties?: winbook.v1.IEstado);

            /** Estado ts. */
            public ts: number;

            /** Estado mid. */
            public mid?: (number|null);

            /** Estado bid. */
            public bid?: (number|null);

            /** Estado ask. */
            public ask?: (number|null);

            /** Estado spread. */
            public spread?: (number|null);

            /** Estado ladder. */
            public ladder: winbook.v1.INivel[];

            /** Estado zonas. */
            public zonas: winbook.v1.IZona[];

            /** Estado pernadas. */
            public pernadas: number;

            /** Estado pernadaMediana. */
            public pernadaMediana?: (number|null);

            /** Estado alvo. */
            public alvo?: (number|null);

            /** Estado stop. */
            public stop?: (number|null);

            /** Estado posicao. */
            public posicao?: (winbook.v1.IPosicao|null);

            /** Estado trades. */
            public trades: winbook.v1.ITrade[];

            /** Estado stats. */
            public stats?: (winbook.v1.IStats|null);

            /** Estado sigma. */
            public sigma?: (number|null);

            /** Estado ponte. */
            public ponte: boolean;

            /** Estado ponteEstado. */
            public ponteEstado: string;

            /** Estado ativo. */
            public ativo: boolean;

            /** Estado modo. */
            public modo: string;

            /** Estado ponteErro. */
            public ponteErro?: (string|null);

            /** Estado agressaoCompra. */
            public agressaoCompra: (number|Long);

            /** Estado agressaoVenda. */
            public agressaoVenda: (number|Long);

            /** Estado volAgressivoCompra. */
            public volAgressivoCompra: number;

            /** Estado volAgressivoVenda. */
            public volAgressivoVenda: number;

            /** Estado volPorSegundo. */
            public volPorSegundo: winbook.v1.IVolumeSegundo[];

            /** Estado coleta. */
            public coleta?: (winbook.v1.IColeta|null);

            /** Estado arquivo. */
            public arquivo?: (winbook.v1.IArquivo|null);

            /** Estado motor. */
            public motor?: (winbook.v1.IMotor|null);

            /** Estado microestrutura. */
            public microestrutura?: (winbook.v1.IMicroestrutura|null);

            /** Estado erro. */
            public erro?: (string|null);

            /** Estado risco. */
            public risco?: (winbook.v1.IRisco|null);

            /** Estado semDadoS. */
            public semDadoS?: (number|null);

            /**
             * Creates a new Estado instance using the specified properties.
             * @param [properties] Properties to set
             * @returns Estado instance
             */
            public static create(properties?: winbook.v1.IEstado): winbook.v1.Estado;

            /**
             * Encodes the specified Estado message. Does not implicitly {@link winbook.v1.Estado.verify|verify} messages.
             * @param message Estado message or plain object to encode
             * @param [writer] Writer to encode to
             * @returns Writer
             */
            public static encode(message: winbook.v1.IEstado, writer?: $protobuf.Writer): $protobuf.Writer;

            /**
             * Encodes the specified Estado message, length delimited. Does not implicitly {@link winbook.v1.Estado.verify|verify} messages.
             * @param message Estado message or plain object to encode
             * @param [writer] Writer to encode to
             * @returns Writer
             */
            public static encodeDelimited(message: winbook.v1.IEstado, writer?: $protobuf.Writer): $protobuf.Writer;

            /**
             * Decodes an Estado message from the specified reader or buffer.
             * @param reader Reader or buffer to decode from
             * @param [length] Message length if known beforehand
             * @returns Estado
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            public static decode(reader: ($protobuf.Reader|Uint8Array), length?: number): winbook.v1.Estado;

            /**
             * Decodes an Estado message from the specified reader or buffer, length delimited.
             * @param reader Reader or buffer to decode from
             * @returns Estado
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            public static decodeDelimited(reader: ($protobuf.Reader|Uint8Array)): winbook.v1.Estado;

            /**
             * Verifies an Estado message.
             * @param message Plain object to verify
             * @returns `null` if valid, otherwise the reason why it is not
             */
            public static verify(message: { [k: string]: any }): (string|null);

            /**
             * Creates an Estado message from a plain object. Also converts values to their respective internal types.
             * @param object Plain object
             * @returns Estado
             */
            public static fromObject(object: { [k: string]: any }): winbook.v1.Estado;

            /**
             * Creates a plain object from an Estado message. Also converts values to other types if specified.
             * @param message Estado
             * @param [options] Conversion options
             * @returns Plain object
             */
            public static toObject(message: winbook.v1.Estado, options?: $protobuf.IConversionOptions): { [k: string]: any };

            /**
             * Converts this Estado to JSON.
             * @returns JSON object
             */
            public toJSON(): { [k: string]: any };

            /**
             * Gets the default type url for Estado
             * @param [typeUrlPrefix] your custom typeUrlPrefix(default "type.googleapis.com")
             * @returns The default type url
             */
            public static getTypeUrl(typeUrlPrefix?: string): string;
        }

        /** Properties of a Nivel. */
        interface INivel {

            /** Nivel lado */
            lado?: (number|null);

            /** Nivel preco */
            preco?: (number|null);

            /** Nivel volume */
            volume?: (number|null);
        }

        /** Represents a Nivel. */
        class Nivel implements INivel {

            /**
             * Constructs a new Nivel.
             * @param [properties] Properties to set
             */
            constructor(properties?: winbook.v1.INivel);

            /** Nivel lado. */
            public lado: number;

            /** Nivel preco. */
            public preco: number;

            /** Nivel volume. */
            public volume: number;

            /**
             * Creates a new Nivel instance using the specified properties.
             * @param [properties] Properties to set
             * @returns Nivel instance
             */
            public static create(properties?: winbook.v1.INivel): winbook.v1.Nivel;

            /**
             * Encodes the specified Nivel message. Does not implicitly {@link winbook.v1.Nivel.verify|verify} messages.
             * @param message Nivel message or plain object to encode
             * @param [writer] Writer to encode to
             * @returns Writer
             */
            public static encode(message: winbook.v1.INivel, writer?: $protobuf.Writer): $protobuf.Writer;

            /**
             * Encodes the specified Nivel message, length delimited. Does not implicitly {@link winbook.v1.Nivel.verify|verify} messages.
             * @param message Nivel message or plain object to encode
             * @param [writer] Writer to encode to
             * @returns Writer
             */
            public static encodeDelimited(message: winbook.v1.INivel, writer?: $protobuf.Writer): $protobuf.Writer;

            /**
             * Decodes a Nivel message from the specified reader or buffer.
             * @param reader Reader or buffer to decode from
             * @param [length] Message length if known beforehand
             * @returns Nivel
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            public static decode(reader: ($protobuf.Reader|Uint8Array), length?: number): winbook.v1.Nivel;

            /**
             * Decodes a Nivel message from the specified reader or buffer, length delimited.
             * @param reader Reader or buffer to decode from
             * @returns Nivel
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            public static decodeDelimited(reader: ($protobuf.Reader|Uint8Array)): winbook.v1.Nivel;

            /**
             * Verifies a Nivel message.
             * @param message Plain object to verify
             * @returns `null` if valid, otherwise the reason why it is not
             */
            public static verify(message: { [k: string]: any }): (string|null);

            /**
             * Creates a Nivel message from a plain object. Also converts values to their respective internal types.
             * @param object Plain object
             * @returns Nivel
             */
            public static fromObject(object: { [k: string]: any }): winbook.v1.Nivel;

            /**
             * Creates a plain object from a Nivel message. Also converts values to other types if specified.
             * @param message Nivel
             * @param [options] Conversion options
             * @returns Plain object
             */
            public static toObject(message: winbook.v1.Nivel, options?: $protobuf.IConversionOptions): { [k: string]: any };

            /**
             * Converts this Nivel to JSON.
             * @returns JSON object
             */
            public toJSON(): { [k: string]: any };

            /**
             * Gets the default type url for Nivel
             * @param [typeUrlPrefix] your custom typeUrlPrefix(default "type.googleapis.com")
             * @returns The default type url
             */
            public static getTypeUrl(typeUrlPrefix?: string): string;
        }

        /** Properties of a Zona. */
        interface IZona {

            /** Zona lo */
            lo?: (number|null);

            /** Zona hi */
            hi?: (number|null);
        }

        /** Represents a Zona. */
        class Zona implements IZona {

            /**
             * Constructs a new Zona.
             * @param [properties] Properties to set
             */
            constructor(properties?: winbook.v1.IZona);

            /** Zona lo. */
            public lo: number;

            /** Zona hi. */
            public hi: number;

            /**
             * Creates a new Zona instance using the specified properties.
             * @param [properties] Properties to set
             * @returns Zona instance
             */
            public static create(properties?: winbook.v1.IZona): winbook.v1.Zona;

            /**
             * Encodes the specified Zona message. Does not implicitly {@link winbook.v1.Zona.verify|verify} messages.
             * @param message Zona message or plain object to encode
             * @param [writer] Writer to encode to
             * @returns Writer
             */
            public static encode(message: winbook.v1.IZona, writer?: $protobuf.Writer): $protobuf.Writer;

            /**
             * Encodes the specified Zona message, length delimited. Does not implicitly {@link winbook.v1.Zona.verify|verify} messages.
             * @param message Zona message or plain object to encode
             * @param [writer] Writer to encode to
             * @returns Writer
             */
            public static encodeDelimited(message: winbook.v1.IZona, writer?: $protobuf.Writer): $protobuf.Writer;

            /**
             * Decodes a Zona message from the specified reader or buffer.
             * @param reader Reader or buffer to decode from
             * @param [length] Message length if known beforehand
             * @returns Zona
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            public static decode(reader: ($protobuf.Reader|Uint8Array), length?: number): winbook.v1.Zona;

            /**
             * Decodes a Zona message from the specified reader or buffer, length delimited.
             * @param reader Reader or buffer to decode from
             * @returns Zona
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            public static decodeDelimited(reader: ($protobuf.Reader|Uint8Array)): winbook.v1.Zona;

            /**
             * Verifies a Zona message.
             * @param message Plain object to verify
             * @returns `null` if valid, otherwise the reason why it is not
             */
            public static verify(message: { [k: string]: any }): (string|null);

            /**
             * Creates a Zona message from a plain object. Also converts values to their respective internal types.
             * @param object Plain object
             * @returns Zona
             */
            public static fromObject(object: { [k: string]: any }): winbook.v1.Zona;

            /**
             * Creates a plain object from a Zona message. Also converts values to other types if specified.
             * @param message Zona
             * @param [options] Conversion options
             * @returns Plain object
             */
            public static toObject(message: winbook.v1.Zona, options?: $protobuf.IConversionOptions): { [k: string]: any };

            /**
             * Converts this Zona to JSON.
             * @returns JSON object
             */
            public toJSON(): { [k: string]: any };

            /**
             * Gets the default type url for Zona
             * @param [typeUrlPrefix] your custom typeUrlPrefix(default "type.googleapis.com")
             * @returns The default type url
             */
            public static getTypeUrl(typeUrlPrefix?: string): string;
        }

        /** Properties of a Posicao. */
        interface IPosicao {

            /** Posicao direcao */
            direcao?: (number|null);

            /** Posicao entrada */
            entrada?: (number|null);

            /** Posicao alvo */
            alvo?: (number|null);

            /** Posicao stop */
            stop?: (number|null);

            /** Posicao abre */
            abre?: (number|Long|null);
        }

        /** Represents a Posicao. */
        class Posicao implements IPosicao {

            /**
             * Constructs a new Posicao.
             * @param [properties] Properties to set
             */
            constructor(properties?: winbook.v1.IPosicao);

            /** Posicao direcao. */
            public direcao: number;

            /** Posicao entrada. */
            public entrada: number;

            /** Posicao alvo. */
            public alvo: number;

            /** Posicao stop. */
            public stop: number;

            /** Posicao abre. */
            public abre: (number|Long);

            /**
             * Creates a new Posicao instance using the specified properties.
             * @param [properties] Properties to set
             * @returns Posicao instance
             */
            public static create(properties?: winbook.v1.IPosicao): winbook.v1.Posicao;

            /**
             * Encodes the specified Posicao message. Does not implicitly {@link winbook.v1.Posicao.verify|verify} messages.
             * @param message Posicao message or plain object to encode
             * @param [writer] Writer to encode to
             * @returns Writer
             */
            public static encode(message: winbook.v1.IPosicao, writer?: $protobuf.Writer): $protobuf.Writer;

            /**
             * Encodes the specified Posicao message, length delimited. Does not implicitly {@link winbook.v1.Posicao.verify|verify} messages.
             * @param message Posicao message or plain object to encode
             * @param [writer] Writer to encode to
             * @returns Writer
             */
            public static encodeDelimited(message: winbook.v1.IPosicao, writer?: $protobuf.Writer): $protobuf.Writer;

            /**
             * Decodes a Posicao message from the specified reader or buffer.
             * @param reader Reader or buffer to decode from
             * @param [length] Message length if known beforehand
             * @returns Posicao
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            public static decode(reader: ($protobuf.Reader|Uint8Array), length?: number): winbook.v1.Posicao;

            /**
             * Decodes a Posicao message from the specified reader or buffer, length delimited.
             * @param reader Reader or buffer to decode from
             * @returns Posicao
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            public static decodeDelimited(reader: ($protobuf.Reader|Uint8Array)): winbook.v1.Posicao;

            /**
             * Verifies a Posicao message.
             * @param message Plain object to verify
             * @returns `null` if valid, otherwise the reason why it is not
             */
            public static verify(message: { [k: string]: any }): (string|null);

            /**
             * Creates a Posicao message from a plain object. Also converts values to their respective internal types.
             * @param object Plain object
             * @returns Posicao
             */
            public static fromObject(object: { [k: string]: any }): winbook.v1.Posicao;

            /**
             * Creates a plain object from a Posicao message. Also converts values to other types if specified.
             * @param message Posicao
             * @param [options] Conversion options
             * @returns Plain object
             */
            public static toObject(message: winbook.v1.Posicao, options?: $protobuf.IConversionOptions): { [k: string]: any };

            /**
             * Converts this Posicao to JSON.
             * @returns JSON object
             */
            public toJSON(): { [k: string]: any };

            /**
             * Gets the default type url for Posicao
             * @param [typeUrlPrefix] your custom typeUrlPrefix(default "type.googleapis.com")
             * @returns The default type url
             */
            public static getTypeUrl(typeUrlPrefix?: string): string;
        }

        /** Properties of a Trade. */
        interface ITrade {

            /** Trade entrada */
            entrada?: (number|null);

            /** Trade saida */
            saida?: (number|null);

            /** Trade direcao */
            direcao?: (number|null);

            /** Trade bruto */
            bruto?: (number|null);

            /** Trade pnl */
            pnl?: (number|null);

            /** Trade motivo */
            motivo?: (string|null);

            /** Trade abre */
            abre?: (number|Long|null);

            /** Trade fecha */
            fecha?: (number|Long|null);

            /** Trade dur */
            dur?: (number|null);
        }

        /** Represents a Trade. */
        class Trade implements ITrade {

            /**
             * Constructs a new Trade.
             * @param [properties] Properties to set
             */
            constructor(properties?: winbook.v1.ITrade);

            /** Trade entrada. */
            public entrada: number;

            /** Trade saida. */
            public saida: number;

            /** Trade direcao. */
            public direcao: number;

            /** Trade bruto. */
            public bruto: number;

            /** Trade pnl. */
            public pnl: number;

            /** Trade motivo. */
            public motivo: string;

            /** Trade abre. */
            public abre: (number|Long);

            /** Trade fecha. */
            public fecha: (number|Long);

            /** Trade dur. */
            public dur: number;

            /**
             * Creates a new Trade instance using the specified properties.
             * @param [properties] Properties to set
             * @returns Trade instance
             */
            public static create(properties?: winbook.v1.ITrade): winbook.v1.Trade;

            /**
             * Encodes the specified Trade message. Does not implicitly {@link winbook.v1.Trade.verify|verify} messages.
             * @param message Trade message or plain object to encode
             * @param [writer] Writer to encode to
             * @returns Writer
             */
            public static encode(message: winbook.v1.ITrade, writer?: $protobuf.Writer): $protobuf.Writer;

            /**
             * Encodes the specified Trade message, length delimited. Does not implicitly {@link winbook.v1.Trade.verify|verify} messages.
             * @param message Trade message or plain object to encode
             * @param [writer] Writer to encode to
             * @returns Writer
             */
            public static encodeDelimited(message: winbook.v1.ITrade, writer?: $protobuf.Writer): $protobuf.Writer;

            /**
             * Decodes a Trade message from the specified reader or buffer.
             * @param reader Reader or buffer to decode from
             * @param [length] Message length if known beforehand
             * @returns Trade
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            public static decode(reader: ($protobuf.Reader|Uint8Array), length?: number): winbook.v1.Trade;

            /**
             * Decodes a Trade message from the specified reader or buffer, length delimited.
             * @param reader Reader or buffer to decode from
             * @returns Trade
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            public static decodeDelimited(reader: ($protobuf.Reader|Uint8Array)): winbook.v1.Trade;

            /**
             * Verifies a Trade message.
             * @param message Plain object to verify
             * @returns `null` if valid, otherwise the reason why it is not
             */
            public static verify(message: { [k: string]: any }): (string|null);

            /**
             * Creates a Trade message from a plain object. Also converts values to their respective internal types.
             * @param object Plain object
             * @returns Trade
             */
            public static fromObject(object: { [k: string]: any }): winbook.v1.Trade;

            /**
             * Creates a plain object from a Trade message. Also converts values to other types if specified.
             * @param message Trade
             * @param [options] Conversion options
             * @returns Plain object
             */
            public static toObject(message: winbook.v1.Trade, options?: $protobuf.IConversionOptions): { [k: string]: any };

            /**
             * Converts this Trade to JSON.
             * @returns JSON object
             */
            public toJSON(): { [k: string]: any };

            /**
             * Gets the default type url for Trade
             * @param [typeUrlPrefix] your custom typeUrlPrefix(default "type.googleapis.com")
             * @returns The default type url
             */
            public static getTypeUrl(typeUrlPrefix?: string): string;
        }

        /** Properties of a Stats. */
        interface IStats {

            /** Stats n */
            n?: (number|null);

            /** Stats total */
            total?: (number|null);

            /** Stats mediana */
            mediana?: (number|null);

            /** Stats acerto */
            acerto?: (number|null);
        }

        /** Represents a Stats. */
        class Stats implements IStats {

            /**
             * Constructs a new Stats.
             * @param [properties] Properties to set
             */
            constructor(properties?: winbook.v1.IStats);

            /** Stats n. */
            public n: number;

            /** Stats total. */
            public total: number;

            /** Stats mediana. */
            public mediana?: (number|null);

            /** Stats acerto. */
            public acerto?: (number|null);

            /**
             * Creates a new Stats instance using the specified properties.
             * @param [properties] Properties to set
             * @returns Stats instance
             */
            public static create(properties?: winbook.v1.IStats): winbook.v1.Stats;

            /**
             * Encodes the specified Stats message. Does not implicitly {@link winbook.v1.Stats.verify|verify} messages.
             * @param message Stats message or plain object to encode
             * @param [writer] Writer to encode to
             * @returns Writer
             */
            public static encode(message: winbook.v1.IStats, writer?: $protobuf.Writer): $protobuf.Writer;

            /**
             * Encodes the specified Stats message, length delimited. Does not implicitly {@link winbook.v1.Stats.verify|verify} messages.
             * @param message Stats message or plain object to encode
             * @param [writer] Writer to encode to
             * @returns Writer
             */
            public static encodeDelimited(message: winbook.v1.IStats, writer?: $protobuf.Writer): $protobuf.Writer;

            /**
             * Decodes a Stats message from the specified reader or buffer.
             * @param reader Reader or buffer to decode from
             * @param [length] Message length if known beforehand
             * @returns Stats
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            public static decode(reader: ($protobuf.Reader|Uint8Array), length?: number): winbook.v1.Stats;

            /**
             * Decodes a Stats message from the specified reader or buffer, length delimited.
             * @param reader Reader or buffer to decode from
             * @returns Stats
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            public static decodeDelimited(reader: ($protobuf.Reader|Uint8Array)): winbook.v1.Stats;

            /**
             * Verifies a Stats message.
             * @param message Plain object to verify
             * @returns `null` if valid, otherwise the reason why it is not
             */
            public static verify(message: { [k: string]: any }): (string|null);

            /**
             * Creates a Stats message from a plain object. Also converts values to their respective internal types.
             * @param object Plain object
             * @returns Stats
             */
            public static fromObject(object: { [k: string]: any }): winbook.v1.Stats;

            /**
             * Creates a plain object from a Stats message. Also converts values to other types if specified.
             * @param message Stats
             * @param [options] Conversion options
             * @returns Plain object
             */
            public static toObject(message: winbook.v1.Stats, options?: $protobuf.IConversionOptions): { [k: string]: any };

            /**
             * Converts this Stats to JSON.
             * @returns JSON object
             */
            public toJSON(): { [k: string]: any };

            /**
             * Gets the default type url for Stats
             * @param [typeUrlPrefix] your custom typeUrlPrefix(default "type.googleapis.com")
             * @returns The default type url
             */
            public static getTypeUrl(typeUrlPrefix?: string): string;
        }

        /** Properties of a VolumeSegundo. */
        interface IVolumeSegundo {

            /** VolumeSegundo epochS */
            epochS?: (number|Long|null);

            /** VolumeSegundo compraDecimos */
            compraDecimos?: (number|null);

            /** VolumeSegundo vendaDecimos */
            vendaDecimos?: (number|null);
        }

        /** Represents a VolumeSegundo. */
        class VolumeSegundo implements IVolumeSegundo {

            /**
             * Constructs a new VolumeSegundo.
             * @param [properties] Properties to set
             */
            constructor(properties?: winbook.v1.IVolumeSegundo);

            /** VolumeSegundo epochS. */
            public epochS: (number|Long);

            /** VolumeSegundo compraDecimos. */
            public compraDecimos: number;

            /** VolumeSegundo vendaDecimos. */
            public vendaDecimos: number;

            /**
             * Creates a new VolumeSegundo instance using the specified properties.
             * @param [properties] Properties to set
             * @returns VolumeSegundo instance
             */
            public static create(properties?: winbook.v1.IVolumeSegundo): winbook.v1.VolumeSegundo;

            /**
             * Encodes the specified VolumeSegundo message. Does not implicitly {@link winbook.v1.VolumeSegundo.verify|verify} messages.
             * @param message VolumeSegundo message or plain object to encode
             * @param [writer] Writer to encode to
             * @returns Writer
             */
            public static encode(message: winbook.v1.IVolumeSegundo, writer?: $protobuf.Writer): $protobuf.Writer;

            /**
             * Encodes the specified VolumeSegundo message, length delimited. Does not implicitly {@link winbook.v1.VolumeSegundo.verify|verify} messages.
             * @param message VolumeSegundo message or plain object to encode
             * @param [writer] Writer to encode to
             * @returns Writer
             */
            public static encodeDelimited(message: winbook.v1.IVolumeSegundo, writer?: $protobuf.Writer): $protobuf.Writer;

            /**
             * Decodes a VolumeSegundo message from the specified reader or buffer.
             * @param reader Reader or buffer to decode from
             * @param [length] Message length if known beforehand
             * @returns VolumeSegundo
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            public static decode(reader: ($protobuf.Reader|Uint8Array), length?: number): winbook.v1.VolumeSegundo;

            /**
             * Decodes a VolumeSegundo message from the specified reader or buffer, length delimited.
             * @param reader Reader or buffer to decode from
             * @returns VolumeSegundo
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            public static decodeDelimited(reader: ($protobuf.Reader|Uint8Array)): winbook.v1.VolumeSegundo;

            /**
             * Verifies a VolumeSegundo message.
             * @param message Plain object to verify
             * @returns `null` if valid, otherwise the reason why it is not
             */
            public static verify(message: { [k: string]: any }): (string|null);

            /**
             * Creates a VolumeSegundo message from a plain object. Also converts values to their respective internal types.
             * @param object Plain object
             * @returns VolumeSegundo
             */
            public static fromObject(object: { [k: string]: any }): winbook.v1.VolumeSegundo;

            /**
             * Creates a plain object from a VolumeSegundo message. Also converts values to other types if specified.
             * @param message VolumeSegundo
             * @param [options] Conversion options
             * @returns Plain object
             */
            public static toObject(message: winbook.v1.VolumeSegundo, options?: $protobuf.IConversionOptions): { [k: string]: any };

            /**
             * Converts this VolumeSegundo to JSON.
             * @returns JSON object
             */
            public toJSON(): { [k: string]: any };

            /**
             * Gets the default type url for VolumeSegundo
             * @param [typeUrlPrefix] your custom typeUrlPrefix(default "type.googleapis.com")
             * @returns The default type url
             */
            public static getTypeUrl(typeUrlPrefix?: string): string;
        }

        /** Properties of a Coleta. */
        interface IColeta {

            /** Coleta rttP50Ms */
            rttP50Ms?: (number|null);

            /** Coleta rttP95Ms */
            rttP95Ms?: (number|null);

            /** Coleta rttP99Ms */
            rttP99Ms?: (number|null);

            /** Coleta ticks */
            ticks?: (number|Long|null);

            /** Coleta snapshots */
            snapshots?: (number|Long|null);

            /** Coleta cobertura */
            cobertura?: (number|null);

            /** Coleta lacunas */
            lacunas?: (number|null);

            /** Coleta lacunasS */
            lacunasS?: (number|null);

            /** Coleta tickOk */
            tickOk?: (boolean|null);

            /** Coleta bookOk */
            bookOk?: (boolean|null);

            /** Coleta nTick */
            nTick?: (number|Long|null);

            /** Coleta nSnap */
            nSnap?: (number|Long|null);

            /** Coleta idadeTickS */
            idadeTickS?: (number|null);

            /** Coleta idadeBookS */
            idadeBookS?: (number|null);

            /** Coleta reconexoes */
            reconexoes?: (number|Long|null);

            /** Coleta latMed */
            latMed?: (number|null);

            /** Coleta latP95 */
            latP95?: (number|null);

            /** Coleta uptime */
            uptime?: (number|null);
        }

        /** Represents a Coleta. */
        class Coleta implements IColeta {

            /**
             * Constructs a new Coleta.
             * @param [properties] Properties to set
             */
            constructor(properties?: winbook.v1.IColeta);

            /** Coleta rttP50Ms. */
            public rttP50Ms?: (number|null);

            /** Coleta rttP95Ms. */
            public rttP95Ms?: (number|null);

            /** Coleta rttP99Ms. */
            public rttP99Ms?: (number|null);

            /** Coleta ticks. */
            public ticks: (number|Long);

            /** Coleta snapshots. */
            public snapshots: (number|Long);

            /** Coleta cobertura. */
            public cobertura?: (number|null);

            /** Coleta lacunas. */
            public lacunas?: (number|null);

            /** Coleta lacunasS. */
            public lacunasS?: (number|null);

            /** Coleta tickOk. */
            public tickOk?: (boolean|null);

            /** Coleta bookOk. */
            public bookOk?: (boolean|null);

            /** Coleta nTick. */
            public nTick?: (number|Long|null);

            /** Coleta nSnap. */
            public nSnap?: (number|Long|null);

            /** Coleta idadeTickS. */
            public idadeTickS?: (number|null);

            /** Coleta idadeBookS. */
            public idadeBookS?: (number|null);

            /** Coleta reconexoes. */
            public reconexoes?: (number|Long|null);

            /** Coleta latMed. */
            public latMed?: (number|null);

            /** Coleta latP95. */
            public latP95?: (number|null);

            /** Coleta uptime. */
            public uptime?: (number|null);

            /**
             * Creates a new Coleta instance using the specified properties.
             * @param [properties] Properties to set
             * @returns Coleta instance
             */
            public static create(properties?: winbook.v1.IColeta): winbook.v1.Coleta;

            /**
             * Encodes the specified Coleta message. Does not implicitly {@link winbook.v1.Coleta.verify|verify} messages.
             * @param message Coleta message or plain object to encode
             * @param [writer] Writer to encode to
             * @returns Writer
             */
            public static encode(message: winbook.v1.IColeta, writer?: $protobuf.Writer): $protobuf.Writer;

            /**
             * Encodes the specified Coleta message, length delimited. Does not implicitly {@link winbook.v1.Coleta.verify|verify} messages.
             * @param message Coleta message or plain object to encode
             * @param [writer] Writer to encode to
             * @returns Writer
             */
            public static encodeDelimited(message: winbook.v1.IColeta, writer?: $protobuf.Writer): $protobuf.Writer;

            /**
             * Decodes a Coleta message from the specified reader or buffer.
             * @param reader Reader or buffer to decode from
             * @param [length] Message length if known beforehand
             * @returns Coleta
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            public static decode(reader: ($protobuf.Reader|Uint8Array), length?: number): winbook.v1.Coleta;

            /**
             * Decodes a Coleta message from the specified reader or buffer, length delimited.
             * @param reader Reader or buffer to decode from
             * @returns Coleta
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            public static decodeDelimited(reader: ($protobuf.Reader|Uint8Array)): winbook.v1.Coleta;

            /**
             * Verifies a Coleta message.
             * @param message Plain object to verify
             * @returns `null` if valid, otherwise the reason why it is not
             */
            public static verify(message: { [k: string]: any }): (string|null);

            /**
             * Creates a Coleta message from a plain object. Also converts values to their respective internal types.
             * @param object Plain object
             * @returns Coleta
             */
            public static fromObject(object: { [k: string]: any }): winbook.v1.Coleta;

            /**
             * Creates a plain object from a Coleta message. Also converts values to other types if specified.
             * @param message Coleta
             * @param [options] Conversion options
             * @returns Plain object
             */
            public static toObject(message: winbook.v1.Coleta, options?: $protobuf.IConversionOptions): { [k: string]: any };

            /**
             * Converts this Coleta to JSON.
             * @returns JSON object
             */
            public toJSON(): { [k: string]: any };

            /**
             * Gets the default type url for Coleta
             * @param [typeUrlPrefix] your custom typeUrlPrefix(default "type.googleapis.com")
             * @returns The default type url
             */
            public static getTypeUrl(typeUrlPrefix?: string): string;
        }

        /** Properties of an Arquivo. */
        interface IArquivo {

            /** Arquivo linhas */
            linhas?: (number|Long|null);

            /** Arquivo mb */
            mb?: (number|null);

            /** Arquivo caminho */
            caminho?: (string|null);

            /** Arquivo buffer */
            buffer?: (number|Long|null);

            /** Arquivo decisoes */
            decisoes?: (number|Long|null);

            /** Arquivo descartados */
            descartados?: (number|Long|null);

            /** Arquivo conectado */
            conectado?: (boolean|null);

            /** Arquivo erro */
            erro?: (string|null);

            /** Arquivo gravados */
            gravados?: ({ [k: string]: (number|Long) }|null);
        }

        /** Represents an Arquivo. */
        class Arquivo implements IArquivo {

            /**
             * Constructs a new Arquivo.
             * @param [properties] Properties to set
             */
            constructor(properties?: winbook.v1.IArquivo);

            /** Arquivo linhas. */
            public linhas?: (number|Long|null);

            /** Arquivo mb. */
            public mb?: (number|null);

            /** Arquivo caminho. */
            public caminho?: (string|null);

            /** Arquivo buffer. */
            public buffer?: (number|Long|null);

            /** Arquivo decisoes. */
            public decisoes?: (number|Long|null);

            /** Arquivo descartados. */
            public descartados?: (number|Long|null);

            /** Arquivo conectado. */
            public conectado?: (boolean|null);

            /** Arquivo erro. */
            public erro?: (string|null);

            /** Arquivo gravados. */
            public gravados: { [k: string]: (number|Long) };

            /**
             * Creates a new Arquivo instance using the specified properties.
             * @param [properties] Properties to set
             * @returns Arquivo instance
             */
            public static create(properties?: winbook.v1.IArquivo): winbook.v1.Arquivo;

            /**
             * Encodes the specified Arquivo message. Does not implicitly {@link winbook.v1.Arquivo.verify|verify} messages.
             * @param message Arquivo message or plain object to encode
             * @param [writer] Writer to encode to
             * @returns Writer
             */
            public static encode(message: winbook.v1.IArquivo, writer?: $protobuf.Writer): $protobuf.Writer;

            /**
             * Encodes the specified Arquivo message, length delimited. Does not implicitly {@link winbook.v1.Arquivo.verify|verify} messages.
             * @param message Arquivo message or plain object to encode
             * @param [writer] Writer to encode to
             * @returns Writer
             */
            public static encodeDelimited(message: winbook.v1.IArquivo, writer?: $protobuf.Writer): $protobuf.Writer;

            /**
             * Decodes an Arquivo message from the specified reader or buffer.
             * @param reader Reader or buffer to decode from
             * @param [length] Message length if known beforehand
             * @returns Arquivo
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            public static decode(reader: ($protobuf.Reader|Uint8Array), length?: number): winbook.v1.Arquivo;

            /**
             * Decodes an Arquivo message from the specified reader or buffer, length delimited.
             * @param reader Reader or buffer to decode from
             * @returns Arquivo
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            public static decodeDelimited(reader: ($protobuf.Reader|Uint8Array)): winbook.v1.Arquivo;

            /**
             * Verifies an Arquivo message.
             * @param message Plain object to verify
             * @returns `null` if valid, otherwise the reason why it is not
             */
            public static verify(message: { [k: string]: any }): (string|null);

            /**
             * Creates an Arquivo message from a plain object. Also converts values to their respective internal types.
             * @param object Plain object
             * @returns Arquivo
             */
            public static fromObject(object: { [k: string]: any }): winbook.v1.Arquivo;

            /**
             * Creates a plain object from an Arquivo message. Also converts values to other types if specified.
             * @param message Arquivo
             * @param [options] Conversion options
             * @returns Plain object
             */
            public static toObject(message: winbook.v1.Arquivo, options?: $protobuf.IConversionOptions): { [k: string]: any };

            /**
             * Converts this Arquivo to JSON.
             * @returns JSON object
             */
            public toJSON(): { [k: string]: any };

            /**
             * Gets the default type url for Arquivo
             * @param [typeUrlPrefix] your custom typeUrlPrefix(default "type.googleapis.com")
             * @returns The default type url
             */
            public static getTypeUrl(typeUrlPrefix?: string): string;
        }

        /** Properties of a Motor. */
        interface IMotor {

            /** Motor cicloMs */
            cicloMs?: (number|null);

            /** Motor ciclos */
            ciclos?: (number|Long|null);

            /** Motor cicloP50 */
            cicloP50?: (number|null);

            /** Motor cicloP95 */
            cicloP95?: (number|null);

            /** Motor cicloP99 */
            cicloP99?: (number|null);

            /** Motor watchdog */
            watchdog?: (winbook.v1.IWatchdog|null);
        }

        /** Represents a Motor. */
        class Motor implements IMotor {

            /**
             * Constructs a new Motor.
             * @param [properties] Properties to set
             */
            constructor(properties?: winbook.v1.IMotor);

            /** Motor cicloMs. */
            public cicloMs: number;

            /** Motor ciclos. */
            public ciclos: (number|Long);

            /** Motor cicloP50. */
            public cicloP50?: (number|null);

            /** Motor cicloP95. */
            public cicloP95?: (number|null);

            /** Motor cicloP99. */
            public cicloP99?: (number|null);

            /** Motor watchdog. */
            public watchdog?: (winbook.v1.IWatchdog|null);

            /**
             * Creates a new Motor instance using the specified properties.
             * @param [properties] Properties to set
             * @returns Motor instance
             */
            public static create(properties?: winbook.v1.IMotor): winbook.v1.Motor;

            /**
             * Encodes the specified Motor message. Does not implicitly {@link winbook.v1.Motor.verify|verify} messages.
             * @param message Motor message or plain object to encode
             * @param [writer] Writer to encode to
             * @returns Writer
             */
            public static encode(message: winbook.v1.IMotor, writer?: $protobuf.Writer): $protobuf.Writer;

            /**
             * Encodes the specified Motor message, length delimited. Does not implicitly {@link winbook.v1.Motor.verify|verify} messages.
             * @param message Motor message or plain object to encode
             * @param [writer] Writer to encode to
             * @returns Writer
             */
            public static encodeDelimited(message: winbook.v1.IMotor, writer?: $protobuf.Writer): $protobuf.Writer;

            /**
             * Decodes a Motor message from the specified reader or buffer.
             * @param reader Reader or buffer to decode from
             * @param [length] Message length if known beforehand
             * @returns Motor
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            public static decode(reader: ($protobuf.Reader|Uint8Array), length?: number): winbook.v1.Motor;

            /**
             * Decodes a Motor message from the specified reader or buffer, length delimited.
             * @param reader Reader or buffer to decode from
             * @returns Motor
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            public static decodeDelimited(reader: ($protobuf.Reader|Uint8Array)): winbook.v1.Motor;

            /**
             * Verifies a Motor message.
             * @param message Plain object to verify
             * @returns `null` if valid, otherwise the reason why it is not
             */
            public static verify(message: { [k: string]: any }): (string|null);

            /**
             * Creates a Motor message from a plain object. Also converts values to their respective internal types.
             * @param object Plain object
             * @returns Motor
             */
            public static fromObject(object: { [k: string]: any }): winbook.v1.Motor;

            /**
             * Creates a plain object from a Motor message. Also converts values to other types if specified.
             * @param message Motor
             * @param [options] Conversion options
             * @returns Plain object
             */
            public static toObject(message: winbook.v1.Motor, options?: $protobuf.IConversionOptions): { [k: string]: any };

            /**
             * Converts this Motor to JSON.
             * @returns JSON object
             */
            public toJSON(): { [k: string]: any };

            /**
             * Gets the default type url for Motor
             * @param [typeUrlPrefix] your custom typeUrlPrefix(default "type.googleapis.com")
             * @returns The default type url
             */
            public static getTypeUrl(typeUrlPrefix?: string): string;
        }

        /** Properties of a Watchdog. */
        interface IWatchdog {

            /** Watchdog ok */
            ok?: (boolean|null);

            /** Watchdog motivo */
            motivo?: (string|null);

            /** Watchdog ultimoS */
            ultimoS?: (number|null);
        }

        /** Represents a Watchdog. */
        class Watchdog implements IWatchdog {

            /**
             * Constructs a new Watchdog.
             * @param [properties] Properties to set
             */
            constructor(properties?: winbook.v1.IWatchdog);

            /** Watchdog ok. */
            public ok: boolean;

            /** Watchdog motivo. */
            public motivo?: (string|null);

            /** Watchdog ultimoS. */
            public ultimoS?: (number|null);

            /**
             * Creates a new Watchdog instance using the specified properties.
             * @param [properties] Properties to set
             * @returns Watchdog instance
             */
            public static create(properties?: winbook.v1.IWatchdog): winbook.v1.Watchdog;

            /**
             * Encodes the specified Watchdog message. Does not implicitly {@link winbook.v1.Watchdog.verify|verify} messages.
             * @param message Watchdog message or plain object to encode
             * @param [writer] Writer to encode to
             * @returns Writer
             */
            public static encode(message: winbook.v1.IWatchdog, writer?: $protobuf.Writer): $protobuf.Writer;

            /**
             * Encodes the specified Watchdog message, length delimited. Does not implicitly {@link winbook.v1.Watchdog.verify|verify} messages.
             * @param message Watchdog message or plain object to encode
             * @param [writer] Writer to encode to
             * @returns Writer
             */
            public static encodeDelimited(message: winbook.v1.IWatchdog, writer?: $protobuf.Writer): $protobuf.Writer;

            /**
             * Decodes a Watchdog message from the specified reader or buffer.
             * @param reader Reader or buffer to decode from
             * @param [length] Message length if known beforehand
             * @returns Watchdog
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            public static decode(reader: ($protobuf.Reader|Uint8Array), length?: number): winbook.v1.Watchdog;

            /**
             * Decodes a Watchdog message from the specified reader or buffer, length delimited.
             * @param reader Reader or buffer to decode from
             * @returns Watchdog
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            public static decodeDelimited(reader: ($protobuf.Reader|Uint8Array)): winbook.v1.Watchdog;

            /**
             * Verifies a Watchdog message.
             * @param message Plain object to verify
             * @returns `null` if valid, otherwise the reason why it is not
             */
            public static verify(message: { [k: string]: any }): (string|null);

            /**
             * Creates a Watchdog message from a plain object. Also converts values to their respective internal types.
             * @param object Plain object
             * @returns Watchdog
             */
            public static fromObject(object: { [k: string]: any }): winbook.v1.Watchdog;

            /**
             * Creates a plain object from a Watchdog message. Also converts values to other types if specified.
             * @param message Watchdog
             * @param [options] Conversion options
             * @returns Plain object
             */
            public static toObject(message: winbook.v1.Watchdog, options?: $protobuf.IConversionOptions): { [k: string]: any };

            /**
             * Converts this Watchdog to JSON.
             * @returns JSON object
             */
            public toJSON(): { [k: string]: any };

            /**
             * Gets the default type url for Watchdog
             * @param [typeUrlPrefix] your custom typeUrlPrefix(default "type.googleapis.com")
             * @returns The default type url
             */
            public static getTypeUrl(typeUrlPrefix?: string): string;
        }

        /** Properties of a Microestrutura. */
        interface IMicroestrutura {

            /** Microestrutura poc */
            poc?: (number|null);

            /** Microestrutura vah */
            vah?: (number|null);

            /** Microestrutura val */
            val?: (number|null);

            /** Microestrutura delta */
            delta?: (number|null);

            /** Microestrutura microprice */
            microprice?: (number|null);

            /** Microestrutura bookSkew */
            bookSkew?: (number|null);

            /** Microestrutura ofi */
            ofi?: (number|null);

            /** Microestrutura absorcao */
            absorcao?: (string|null);

            /** Microestrutura exaustao */
            exaustao?: (string|null);
        }

        /** Represents a Microestrutura. */
        class Microestrutura implements IMicroestrutura {

            /**
             * Constructs a new Microestrutura.
             * @param [properties] Properties to set
             */
            constructor(properties?: winbook.v1.IMicroestrutura);

            /** Microestrutura poc. */
            public poc?: (number|null);

            /** Microestrutura vah. */
            public vah?: (number|null);

            /** Microestrutura val. */
            public val?: (number|null);

            /** Microestrutura delta. */
            public delta?: (number|null);

            /** Microestrutura microprice. */
            public microprice?: (number|null);

            /** Microestrutura bookSkew. */
            public bookSkew?: (number|null);

            /** Microestrutura ofi. */
            public ofi?: (number|null);

            /** Microestrutura absorcao. */
            public absorcao?: (string|null);

            /** Microestrutura exaustao. */
            public exaustao?: (string|null);

            /**
             * Creates a new Microestrutura instance using the specified properties.
             * @param [properties] Properties to set
             * @returns Microestrutura instance
             */
            public static create(properties?: winbook.v1.IMicroestrutura): winbook.v1.Microestrutura;

            /**
             * Encodes the specified Microestrutura message. Does not implicitly {@link winbook.v1.Microestrutura.verify|verify} messages.
             * @param message Microestrutura message or plain object to encode
             * @param [writer] Writer to encode to
             * @returns Writer
             */
            public static encode(message: winbook.v1.IMicroestrutura, writer?: $protobuf.Writer): $protobuf.Writer;

            /**
             * Encodes the specified Microestrutura message, length delimited. Does not implicitly {@link winbook.v1.Microestrutura.verify|verify} messages.
             * @param message Microestrutura message or plain object to encode
             * @param [writer] Writer to encode to
             * @returns Writer
             */
            public static encodeDelimited(message: winbook.v1.IMicroestrutura, writer?: $protobuf.Writer): $protobuf.Writer;

            /**
             * Decodes a Microestrutura message from the specified reader or buffer.
             * @param reader Reader or buffer to decode from
             * @param [length] Message length if known beforehand
             * @returns Microestrutura
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            public static decode(reader: ($protobuf.Reader|Uint8Array), length?: number): winbook.v1.Microestrutura;

            /**
             * Decodes a Microestrutura message from the specified reader or buffer, length delimited.
             * @param reader Reader or buffer to decode from
             * @returns Microestrutura
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            public static decodeDelimited(reader: ($protobuf.Reader|Uint8Array)): winbook.v1.Microestrutura;

            /**
             * Verifies a Microestrutura message.
             * @param message Plain object to verify
             * @returns `null` if valid, otherwise the reason why it is not
             */
            public static verify(message: { [k: string]: any }): (string|null);

            /**
             * Creates a Microestrutura message from a plain object. Also converts values to their respective internal types.
             * @param object Plain object
             * @returns Microestrutura
             */
            public static fromObject(object: { [k: string]: any }): winbook.v1.Microestrutura;

            /**
             * Creates a plain object from a Microestrutura message. Also converts values to other types if specified.
             * @param message Microestrutura
             * @param [options] Conversion options
             * @returns Plain object
             */
            public static toObject(message: winbook.v1.Microestrutura, options?: $protobuf.IConversionOptions): { [k: string]: any };

            /**
             * Converts this Microestrutura to JSON.
             * @returns JSON object
             */
            public toJSON(): { [k: string]: any };

            /**
             * Gets the default type url for Microestrutura
             * @param [typeUrlPrefix] your custom typeUrlPrefix(default "type.googleapis.com")
             * @returns The default type url
             */
            public static getTypeUrl(typeUrlPrefix?: string): string;
        }

        /** Properties of a Risco. */
        interface IRisco {

            /** Risco permitido */
            permitido?: (boolean|null);

            /** Risco motivo */
            motivo?: (string|null);
        }

        /** Represents a Risco. */
        class Risco implements IRisco {

            /**
             * Constructs a new Risco.
             * @param [properties] Properties to set
             */
            constructor(properties?: winbook.v1.IRisco);

            /** Risco permitido. */
            public permitido: boolean;

            /** Risco motivo. */
            public motivo?: (string|null);

            /**
             * Creates a new Risco instance using the specified properties.
             * @param [properties] Properties to set
             * @returns Risco instance
             */
            public static create(properties?: winbook.v1.IRisco): winbook.v1.Risco;

            /**
             * Encodes the specified Risco message. Does not implicitly {@link winbook.v1.Risco.verify|verify} messages.
             * @param message Risco message or plain object to encode
             * @param [writer] Writer to encode to
             * @returns Writer
             */
            public static encode(message: winbook.v1.IRisco, writer?: $protobuf.Writer): $protobuf.Writer;

            /**
             * Encodes the specified Risco message, length delimited. Does not implicitly {@link winbook.v1.Risco.verify|verify} messages.
             * @param message Risco message or plain object to encode
             * @param [writer] Writer to encode to
             * @returns Writer
             */
            public static encodeDelimited(message: winbook.v1.IRisco, writer?: $protobuf.Writer): $protobuf.Writer;

            /**
             * Decodes a Risco message from the specified reader or buffer.
             * @param reader Reader or buffer to decode from
             * @param [length] Message length if known beforehand
             * @returns Risco
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            public static decode(reader: ($protobuf.Reader|Uint8Array), length?: number): winbook.v1.Risco;

            /**
             * Decodes a Risco message from the specified reader or buffer, length delimited.
             * @param reader Reader or buffer to decode from
             * @returns Risco
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            public static decodeDelimited(reader: ($protobuf.Reader|Uint8Array)): winbook.v1.Risco;

            /**
             * Verifies a Risco message.
             * @param message Plain object to verify
             * @returns `null` if valid, otherwise the reason why it is not
             */
            public static verify(message: { [k: string]: any }): (string|null);

            /**
             * Creates a Risco message from a plain object. Also converts values to their respective internal types.
             * @param object Plain object
             * @returns Risco
             */
            public static fromObject(object: { [k: string]: any }): winbook.v1.Risco;

            /**
             * Creates a plain object from a Risco message. Also converts values to other types if specified.
             * @param message Risco
             * @param [options] Conversion options
             * @returns Plain object
             */
            public static toObject(message: winbook.v1.Risco, options?: $protobuf.IConversionOptions): { [k: string]: any };

            /**
             * Converts this Risco to JSON.
             * @returns JSON object
             */
            public toJSON(): { [k: string]: any };

            /**
             * Gets the default type url for Risco
             * @param [typeUrlPrefix] your custom typeUrlPrefix(default "type.googleapis.com")
             * @returns The default type url
             */
            public static getTypeUrl(typeUrlPrefix?: string): string;
        }

        /** Properties of an Ack. */
        interface IAck {

            /** Ack cmd */
            cmd?: (string|null);

            /** Ack ok */
            ok?: (boolean|null);

            /** Ack msg */
            msg?: (string|null);

            /** Ack modo */
            modo?: (string|null);
        }

        /** Represents an Ack. */
        class Ack implements IAck {

            /**
             * Constructs a new Ack.
             * @param [properties] Properties to set
             */
            constructor(properties?: winbook.v1.IAck);

            /** Ack cmd. */
            public cmd: string;

            /** Ack ok. */
            public ok: boolean;

            /** Ack msg. */
            public msg?: (string|null);

            /** Ack modo. */
            public modo?: (string|null);

            /**
             * Creates a new Ack instance using the specified properties.
             * @param [properties] Properties to set
             * @returns Ack instance
             */
            public static create(properties?: winbook.v1.IAck): winbook.v1.Ack;

            /**
             * Encodes the specified Ack message. Does not implicitly {@link winbook.v1.Ack.verify|verify} messages.
             * @param message Ack message or plain object to encode
             * @param [writer] Writer to encode to
             * @returns Writer
             */
            public static encode(message: winbook.v1.IAck, writer?: $protobuf.Writer): $protobuf.Writer;

            /**
             * Encodes the specified Ack message, length delimited. Does not implicitly {@link winbook.v1.Ack.verify|verify} messages.
             * @param message Ack message or plain object to encode
             * @param [writer] Writer to encode to
             * @returns Writer
             */
            public static encodeDelimited(message: winbook.v1.IAck, writer?: $protobuf.Writer): $protobuf.Writer;

            /**
             * Decodes an Ack message from the specified reader or buffer.
             * @param reader Reader or buffer to decode from
             * @param [length] Message length if known beforehand
             * @returns Ack
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            public static decode(reader: ($protobuf.Reader|Uint8Array), length?: number): winbook.v1.Ack;

            /**
             * Decodes an Ack message from the specified reader or buffer, length delimited.
             * @param reader Reader or buffer to decode from
             * @returns Ack
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            public static decodeDelimited(reader: ($protobuf.Reader|Uint8Array)): winbook.v1.Ack;

            /**
             * Verifies an Ack message.
             * @param message Plain object to verify
             * @returns `null` if valid, otherwise the reason why it is not
             */
            public static verify(message: { [k: string]: any }): (string|null);

            /**
             * Creates an Ack message from a plain object. Also converts values to their respective internal types.
             * @param object Plain object
             * @returns Ack
             */
            public static fromObject(object: { [k: string]: any }): winbook.v1.Ack;

            /**
             * Creates a plain object from an Ack message. Also converts values to other types if specified.
             * @param message Ack
             * @param [options] Conversion options
             * @returns Plain object
             */
            public static toObject(message: winbook.v1.Ack, options?: $protobuf.IConversionOptions): { [k: string]: any };

            /**
             * Converts this Ack to JSON.
             * @returns JSON object
             */
            public toJSON(): { [k: string]: any };

            /**
             * Gets the default type url for Ack
             * @param [typeUrlPrefix] your custom typeUrlPrefix(default "type.googleapis.com")
             * @returns The default type url
             */
            public static getTypeUrl(typeUrlPrefix?: string): string;
        }

        /** Properties of an ErroMsg. */
        interface IErroMsg {

            /** ErroMsg msg */
            msg?: (string|null);

            /** ErroMsg codigo */
            codigo?: (string|null);
        }

        /** Represents an ErroMsg. */
        class ErroMsg implements IErroMsg {

            /**
             * Constructs a new ErroMsg.
             * @param [properties] Properties to set
             */
            constructor(properties?: winbook.v1.IErroMsg);

            /** ErroMsg msg. */
            public msg: string;

            /** ErroMsg codigo. */
            public codigo?: (string|null);

            /**
             * Creates a new ErroMsg instance using the specified properties.
             * @param [properties] Properties to set
             * @returns ErroMsg instance
             */
            public static create(properties?: winbook.v1.IErroMsg): winbook.v1.ErroMsg;

            /**
             * Encodes the specified ErroMsg message. Does not implicitly {@link winbook.v1.ErroMsg.verify|verify} messages.
             * @param message ErroMsg message or plain object to encode
             * @param [writer] Writer to encode to
             * @returns Writer
             */
            public static encode(message: winbook.v1.IErroMsg, writer?: $protobuf.Writer): $protobuf.Writer;

            /**
             * Encodes the specified ErroMsg message, length delimited. Does not implicitly {@link winbook.v1.ErroMsg.verify|verify} messages.
             * @param message ErroMsg message or plain object to encode
             * @param [writer] Writer to encode to
             * @returns Writer
             */
            public static encodeDelimited(message: winbook.v1.IErroMsg, writer?: $protobuf.Writer): $protobuf.Writer;

            /**
             * Decodes an ErroMsg message from the specified reader or buffer.
             * @param reader Reader or buffer to decode from
             * @param [length] Message length if known beforehand
             * @returns ErroMsg
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            public static decode(reader: ($protobuf.Reader|Uint8Array), length?: number): winbook.v1.ErroMsg;

            /**
             * Decodes an ErroMsg message from the specified reader or buffer, length delimited.
             * @param reader Reader or buffer to decode from
             * @returns ErroMsg
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            public static decodeDelimited(reader: ($protobuf.Reader|Uint8Array)): winbook.v1.ErroMsg;

            /**
             * Verifies an ErroMsg message.
             * @param message Plain object to verify
             * @returns `null` if valid, otherwise the reason why it is not
             */
            public static verify(message: { [k: string]: any }): (string|null);

            /**
             * Creates an ErroMsg message from a plain object. Also converts values to their respective internal types.
             * @param object Plain object
             * @returns ErroMsg
             */
            public static fromObject(object: { [k: string]: any }): winbook.v1.ErroMsg;

            /**
             * Creates a plain object from an ErroMsg message. Also converts values to other types if specified.
             * @param message ErroMsg
             * @param [options] Conversion options
             * @returns Plain object
             */
            public static toObject(message: winbook.v1.ErroMsg, options?: $protobuf.IConversionOptions): { [k: string]: any };

            /**
             * Converts this ErroMsg to JSON.
             * @returns JSON object
             */
            public toJSON(): { [k: string]: any };

            /**
             * Gets the default type url for ErroMsg
             * @param [typeUrlPrefix] your custom typeUrlPrefix(default "type.googleapis.com")
             * @returns The default type url
             */
            public static getTypeUrl(typeUrlPrefix?: string): string;
        }

        /** Properties of a Pong. */
        interface IPong {

            /** Pong ts */
            ts?: (number|null);
        }

        /** Represents a Pong. */
        class Pong implements IPong {

            /**
             * Constructs a new Pong.
             * @param [properties] Properties to set
             */
            constructor(properties?: winbook.v1.IPong);

            /** Pong ts. */
            public ts: number;

            /**
             * Creates a new Pong instance using the specified properties.
             * @param [properties] Properties to set
             * @returns Pong instance
             */
            public static create(properties?: winbook.v1.IPong): winbook.v1.Pong;

            /**
             * Encodes the specified Pong message. Does not implicitly {@link winbook.v1.Pong.verify|verify} messages.
             * @param message Pong message or plain object to encode
             * @param [writer] Writer to encode to
             * @returns Writer
             */
            public static encode(message: winbook.v1.IPong, writer?: $protobuf.Writer): $protobuf.Writer;

            /**
             * Encodes the specified Pong message, length delimited. Does not implicitly {@link winbook.v1.Pong.verify|verify} messages.
             * @param message Pong message or plain object to encode
             * @param [writer] Writer to encode to
             * @returns Writer
             */
            public static encodeDelimited(message: winbook.v1.IPong, writer?: $protobuf.Writer): $protobuf.Writer;

            /**
             * Decodes a Pong message from the specified reader or buffer.
             * @param reader Reader or buffer to decode from
             * @param [length] Message length if known beforehand
             * @returns Pong
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            public static decode(reader: ($protobuf.Reader|Uint8Array), length?: number): winbook.v1.Pong;

            /**
             * Decodes a Pong message from the specified reader or buffer, length delimited.
             * @param reader Reader or buffer to decode from
             * @returns Pong
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            public static decodeDelimited(reader: ($protobuf.Reader|Uint8Array)): winbook.v1.Pong;

            /**
             * Verifies a Pong message.
             * @param message Plain object to verify
             * @returns `null` if valid, otherwise the reason why it is not
             */
            public static verify(message: { [k: string]: any }): (string|null);

            /**
             * Creates a Pong message from a plain object. Also converts values to their respective internal types.
             * @param object Plain object
             * @returns Pong
             */
            public static fromObject(object: { [k: string]: any }): winbook.v1.Pong;

            /**
             * Creates a plain object from a Pong message. Also converts values to other types if specified.
             * @param message Pong
             * @param [options] Conversion options
             * @returns Plain object
             */
            public static toObject(message: winbook.v1.Pong, options?: $protobuf.IConversionOptions): { [k: string]: any };

            /**
             * Converts this Pong to JSON.
             * @returns JSON object
             */
            public toJSON(): { [k: string]: any };

            /**
             * Gets the default type url for Pong
             * @param [typeUrlPrefix] your custom typeUrlPrefix(default "type.googleapis.com")
             * @returns The default type url
             */
            public static getTypeUrl(typeUrlPrefix?: string): string;
        }

        /** Properties of a Hello. */
        interface IHello {

            /** Hello versaoMin */
            versaoMin?: (number|null);

            /** Hello versaoMax */
            versaoMax?: (number|null);

            /** Hello codificacao */
            codificacao?: (string|null);
        }

        /** Represents a Hello. */
        class Hello implements IHello {

            /**
             * Constructs a new Hello.
             * @param [properties] Properties to set
             */
            constructor(properties?: winbook.v1.IHello);

            /** Hello versaoMin. */
            public versaoMin: number;

            /** Hello versaoMax. */
            public versaoMax: number;

            /** Hello codificacao. */
            public codificacao: string;

            /**
             * Creates a new Hello instance using the specified properties.
             * @param [properties] Properties to set
             * @returns Hello instance
             */
            public static create(properties?: winbook.v1.IHello): winbook.v1.Hello;

            /**
             * Encodes the specified Hello message. Does not implicitly {@link winbook.v1.Hello.verify|verify} messages.
             * @param message Hello message or plain object to encode
             * @param [writer] Writer to encode to
             * @returns Writer
             */
            public static encode(message: winbook.v1.IHello, writer?: $protobuf.Writer): $protobuf.Writer;

            /**
             * Encodes the specified Hello message, length delimited. Does not implicitly {@link winbook.v1.Hello.verify|verify} messages.
             * @param message Hello message or plain object to encode
             * @param [writer] Writer to encode to
             * @returns Writer
             */
            public static encodeDelimited(message: winbook.v1.IHello, writer?: $protobuf.Writer): $protobuf.Writer;

            /**
             * Decodes a Hello message from the specified reader or buffer.
             * @param reader Reader or buffer to decode from
             * @param [length] Message length if known beforehand
             * @returns Hello
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            public static decode(reader: ($protobuf.Reader|Uint8Array), length?: number): winbook.v1.Hello;

            /**
             * Decodes a Hello message from the specified reader or buffer, length delimited.
             * @param reader Reader or buffer to decode from
             * @returns Hello
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            public static decodeDelimited(reader: ($protobuf.Reader|Uint8Array)): winbook.v1.Hello;

            /**
             * Verifies a Hello message.
             * @param message Plain object to verify
             * @returns `null` if valid, otherwise the reason why it is not
             */
            public static verify(message: { [k: string]: any }): (string|null);

            /**
             * Creates a Hello message from a plain object. Also converts values to their respective internal types.
             * @param object Plain object
             * @returns Hello
             */
            public static fromObject(object: { [k: string]: any }): winbook.v1.Hello;

            /**
             * Creates a plain object from a Hello message. Also converts values to other types if specified.
             * @param message Hello
             * @param [options] Conversion options
             * @returns Plain object
             */
            public static toObject(message: winbook.v1.Hello, options?: $protobuf.IConversionOptions): { [k: string]: any };

            /**
             * Converts this Hello to JSON.
             * @returns JSON object
             */
            public toJSON(): { [k: string]: any };

            /**
             * Gets the default type url for Hello
             * @param [typeUrlPrefix] your custom typeUrlPrefix(default "type.googleapis.com")
             * @returns The default type url
             */
            public static getTypeUrl(typeUrlPrefix?: string): string;
        }
    }
}
